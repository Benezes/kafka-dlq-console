from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.replay.models import ReplayClaim, ReplayRecord
from tests.helpers import post, replay_body, spring_headers

pytestmark = pytest.mark.django_db


def _seed(kafka, key=b"\xffk1", source=(b"\xffk1", b"other", b"\xffk1", b"tail")):
    kafka.seed("orders", [{"key": item, "payload": "{}"} for item in source])
    kafka.seed("orders.DLT", [{"key": key, "payload": "{}", "headers": spring_headers(offset=0)}])


def _item(client, cluster, **extra):
    return post(client, "replay/preview/", replay_body(cluster, [0], **extra)).json()["items"][0]


def test_newer_record_with_same_byte_key_blocks_replay(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    item = _item(auth_client, cluster)
    assert (item["allowed"], item["reason"], item["newer_offset"]) == (False, "newer_state_exists", 2)
    blocked = post(auth_client, "replay/execute/", replay_body(cluster, [0]))
    assert blocked.status_code == 409
    assert blocked.json()["items"][0]["newer_offset"] == 2
    detail = AuditEvent.objects.get(action="replay.execute").detail
    assert (detail["reason"], detail["newer_offset"]) == ("newer_state_exists", 2)
    assert kafka.produced == []


def test_force_with_reason_overrides_newer_state(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    assert post(auth_client, "replay/execute/", replay_body(cluster, [0], force=True)).status_code == 400
    forced = post(auth_client, "replay/execute/", replay_body(cluster, [0], force=True, force_reason="approved"))
    assert forced.json()["replayed"] == 1
    record = ReplayRecord.objects.get()
    assert (record.forced, record.force_reason) == (True, "approved")
    assert ReplayClaim.objects.count() == 1


@pytest.mark.parametrize("key,source", [(b"k1", (b"k1", b"k2")), (b"\xff", (b"\xff", b"\xfe"))])
def test_different_keys_do_not_block(auth_client, kafka, cluster, dlq_topic, key, source):
    _seed(kafka, key, source)
    item = _item(auth_client, cluster)
    assert (item["allowed"], item["newer_state"]) == (True, "clear")


def test_retention_past_offset_reports_unknown(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka, b"k1", (b"k1", b"k2"))
    kafka.lows[("orders", 0)] = 1
    item = _item(auth_client, cluster)
    assert (item["allowed"], item["newer_state"], item["newer_state_detail"]) == (True, "unknown", "retention_passed")


@override_settings(DLQ_CONSOLE_NEWER_STATE_MAX_MESSAGES=1)
def test_scan_limit_reports_unknown(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    item = _item(auth_client, cluster)
    assert (item["newer_state"], item["newer_state_detail"]) == ("unknown", "scan_limit_reached")


def test_guard_is_skipped_without_key_or_for_other_topics(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka, None)
    assert _item(auth_client, cluster)["newer_state"] == "not_checked"
    _seed(kafka)
    assert _item(auth_client, cluster, target_topic="orders-v2")["newer_state"] == "not_checked"


def test_force_respects_an_active_claim_but_recovers_an_abandoned_one(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    claim = ReplayClaim.objects.create(cluster=cluster, dlq_topic="orders.DLT", partition=0, offset=0)
    body = replay_body(cluster, [0], force=True, force_reason="approved")
    assert post(auth_client, "replay/execute/", body).status_code == 409
    ReplayClaim.objects.filter(pk=claim.pk).update(created_at=timezone.now() - timedelta(hours=1))
    assert post(auth_client, "replay/execute/", body).json()["replayed"] == 1
