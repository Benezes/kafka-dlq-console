import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.test import override_settings

from apps.clusters.models import Cluster
from apps.licensing.service import current_claims
from apps.licensing.verifier import parse_license_key
from apps.replay.models import ReplayRecord
from tests.conftest import SPRING_HEADERS


def _b64url(data: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


@pytest.fixture
def license_keys(tmp_path, settings):
    private = Ed25519PrivateKey.generate()
    public_path = tmp_path / "public.pem"
    public_path.write_bytes(private.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    settings.DLQ_CONSOLE_LICENSE_PUBLIC_KEY = public_path
    return private


def issue(private, plan="team", expired=False):
    now = datetime.now(timezone.utc)
    expires = now - timedelta(days=1) if expired else now + timedelta(days=30)
    payload = {
        "customer": "acme",
        "expires_at": expires.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "issued_at": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "plan": plan,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return f"{_b64url(payload_bytes)}.{_b64url(private.sign(payload_bytes))}"


@pytest.mark.django_db
def test_community_defaults():
    claims = current_claims()
    assert claims.plan == "community"
    assert claims.max_clusters == 1
    assert claims.max_active_dlq_topics == 1
    assert claims.max_replays_per_day == 50


@pytest.mark.django_db
def test_valid_license_unlocks_team(license_keys):
    token = issue(license_keys)
    claims = parse_license_key(token)
    assert claims.plan == "team"
    assert claims.max_clusters == 5


@pytest.mark.django_db
def test_tampered_license_is_rejected(license_keys):
    token = issue(license_keys)
    payload, signature = token.split(".")
    tampered = payload[:-2] + "aa." + signature
    with pytest.raises(Exception):
        parse_license_key(tampered)


@pytest.mark.django_db
def test_expired_license_is_rejected(license_keys):
    token = issue(license_keys, expired=True)
    with pytest.raises(Exception):
        parse_license_key(token)


@pytest.mark.django_db
def test_community_blocks_second_cluster(auth_client):
    first = auth_client.post(
        "/api/clusters/",
        {"name": "one", "bootstrap_servers": "localhost:9092", "security_protocol": "PLAINTEXT"},
        format="json",
    )
    assert first.status_code == 201
    second = auth_client.post(
        "/api/clusters/",
        {"name": "two", "bootstrap_servers": "localhost:9093", "security_protocol": "PLAINTEXT"},
        format="json",
    )
    assert second.status_code == 403


@pytest.mark.django_db
def test_community_daily_replay_limit(auth_client, kafka, cluster, dlq_topic):
    messages = []
    for index in range(51):
        messages.append({"payload": "{}", "headers": SPRING_HEADERS, "offset": index})
        ReplayRecord.objects.create(
            cluster=cluster,
            dlq_topic="orders.DLT",
            partition=0,
            offset=1000 + index,
            target_topic="orders",
            actor="seed",
            status=ReplayRecord.Status.SUCCESS,
        ) if index < 50 else None
    kafka.seed("orders.DLT", messages)
    response = auth_client.post(
        "/api/replay/execute/",
        {"cluster_id": cluster.id, "topic": "orders.DLT", "items": [{"partition": 0, "offset": 50}]},
        format="json",
    )
    assert response.status_code == 403
    assert Cluster.objects.count() == 1
