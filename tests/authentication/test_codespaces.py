"""Codespaces is an explicit demo-only exact-origin mode."""

import pytest
from fastapi.testclient import TestClient

from app.config.codespaces import codespace_origin
from app.main import create_app

ORIGIN = "https://sentinel-test-8000.app.github.dev"


@pytest.fixture
def codespace_environment(monkeypatch):
    monkeypatch.setenv("CODESPACES", "true")
    monkeypatch.setenv("CODESPACE_NAME", "sentinel-test")
    monkeypatch.setenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")


def test_external_origin_requires_explicit_demo(auth_path, codespace_environment):
    assert codespace_origin() == ORIGIN
    with pytest.raises(ValueError):
        create_app(auth_path, ORIGIN)
    with pytest.raises(ValueError):
        create_app(auth_path, ORIGIN, codespace_demo=True)
    with pytest.raises(ValueError):
        create_app(auth_path, "https://other.app.github.dev", demo_mode=True, codespace_demo=True)
    with pytest.raises(ValueError):
        codespace_origin(8001)


def test_codespace_cookies_and_origin(auth_path, codespace_environment):
    app = create_app(auth_path, ORIGIN, demo_mode=True, codespace_demo=True)
    with TestClient(app, base_url=ORIGIN) as client:
        body = {"username": "admin", "password": "local-test-password-123"}
        assert (
            client.post(
                "/api/v1/auth/login", headers={"Origin": "https://other.example"}, json=body
            ).status_code
            == 403
        )
        response = client.post("/api/v1/auth/login", headers={"Origin": ORIGIN}, json=body)
        assert response.status_code == 200
        cookies = response.headers.get_list("set-cookie")
        assert all("Secure" in cookie and "SameSite=strict" in cookie for cookie in cookies)
        assert any("sentinel_session=" in cookie and "HttpOnly" in cookie for cookie in cookies)
        assert client.get("/api/v1/auth/me").status_code == 200
        assert (
            client.get("/api/v1/health", headers={"Host": "untrusted.example"}).status_code == 400
        )
        assert client.post("/api/v1/auth/logout", headers={"Origin": ORIGIN}).status_code == 403
        headers = {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200


def test_not_codespace_without_environment(monkeypatch):
    monkeypatch.delenv("CODESPACES", raising=False)
    with pytest.raises(ValueError):
        codespace_origin()
