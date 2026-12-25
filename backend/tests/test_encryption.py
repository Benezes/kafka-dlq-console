import pytest
from django.test import override_settings

from apps.clusters.models import Cluster
from apps.common.encryption import decrypt_secret, encrypt_secret, get_fernet


@pytest.mark.django_db
def test_credentials_are_encrypted_at_rest_and_hidden_from_api(auth_client):
    get_fernet.cache_clear()
    response = auth_client.post(
        "/api/clusters/",
        {
            "name": "msk",
            "bootstrap_servers": "broker:9096",
            "security_protocol": "SASL_SSL",
            "sasl_mechanism": "SCRAM-SHA-512",
            "username": "svc-dlq",
            "password": "super-secret-password",
        },
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert "password" not in body
    assert "username" not in body
    assert body["has_password"] is True
    cluster = Cluster.objects.get(name="msk")
    assert cluster.password_encrypted != "super-secret-password"
    assert decrypt_secret(cluster.password_encrypted) == "super-secret-password"
    listed = auth_client.get("/api/clusters/").json()
    serialized = str(listed)
    assert "super-secret-password" not in serialized
    assert "svc-dlq" not in serialized


def test_encrypt_roundtrip():
    get_fernet.cache_clear()
    token = encrypt_secret("abc")
    assert token != "abc"
    assert decrypt_secret(token) == "abc"


def test_missing_encryption_key_in_production_fails(monkeypatch):
    get_fernet.cache_clear()
    monkeypatch.delenv("DLQ_CONSOLE_ENCRYPTION_KEY", raising=False)
    with override_settings(DEBUG=False, DLQ_CONSOLE_ENCRYPTION_KEY=""):
        get_fernet.cache_clear()
        with pytest.raises(Exception):
            get_fernet()
    get_fernet.cache_clear()
