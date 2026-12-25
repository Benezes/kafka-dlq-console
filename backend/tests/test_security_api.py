import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_health_and_ready_are_public(api_client):
    assert api_client.get("/api/health/").status_code == 200
    assert api_client.get("/api/ready/").status_code == 200


@pytest.mark.django_db
def test_protected_endpoints_require_auth(api_client):
    assert api_client.get("/api/clusters/").status_code in {401, 403}


@pytest.mark.django_db
def test_login_and_security_headers(api_client):
    get_user_model().objects.create_user(username="admin", password="AdminPassw0rd!")
    csrf = api_client.get("/api/csrf/")
    assert csrf.status_code == 200
    response = api_client.post(
        "/api/auth/login/",
        {"username": "admin", "password": "AdminPassw0rd!"},
        format="json",
    )
    assert response.status_code == 200
    health = api_client.get("/api/health/")
    assert health["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" in health
    me = api_client.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.json()["username"] == "admin"


@pytest.mark.django_db
def test_invalid_bootstrap_is_rejected(auth_client):
    response = auth_client.post(
        "/api/clusters/",
        {"name": "bad", "bootstrap_servers": "not-a-host", "security_protocol": "PLAINTEXT"},
        format="json",
    )
    assert response.status_code == 400
