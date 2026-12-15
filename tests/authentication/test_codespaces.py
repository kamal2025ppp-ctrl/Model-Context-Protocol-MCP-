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


def test_rewritten_browser_origin_requires_exact_referer_and_fetch_site(
    auth_path, codespace_environment
):
    app = create_app(auth_path, ORIGIN, demo_mode=True, codespace_demo=True)
    with TestClient(app, base_url=ORIGIN) as client:
        body = {"username": "admin", "password": "local-test-password-123"}
        headers = {
            "Origin": "http://localhost:8000",
            "Referer": ORIGIN + "/ui/",
            "Sec-Fetch-Site": "same-origin",
        }
        for changed in (
            {"Origin": "https://attacker.example"},
            {"Origin": "null"},
            {"Referer": ORIGIN + ".attacker.example/ui/"},
            {"Referer": ""},
            {"Sec-Fetch-Site": "cross-site"},
            {"Sec-Fetch-Site": ""},
        ):
            denied = client.post("/api/v1/auth/login", headers={**headers, **changed}, json=body)
            assert denied.status_code == 403
        response = client.post("/api/v1/auth/login", headers=headers, json=body)
        assert response.status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 200

        # Rewritten origin does not bypass the CSRF checks on administrative writes.
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 403
        token_headers = {**headers, "X-CSRF-Token": client.cookies["sentinel_csrf"]}
        denied = client.post(
            "/api/v1/agents",
            headers=headers,
            json={"name": "Origin regression", "owner_id": 1},
        )
        assert denied.status_code == 403
        created = client.post(
            "/api/v1/agents",
            headers=token_headers,
            json={"name": "Origin regression", "owner_id": 1},
        )
        assert created.status_code == 201
        assert client.post("/api/v1/auth/logout", headers=token_headers).status_code == 200


def test_rewritten_origin_rejected_in_normal_mode(auth_path):
    origin = "http://127.0.0.1:8000"
    with TestClient(create_app(auth_path, origin), base_url=origin) as client:
        result = client.post(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:8000",
                "Referer": origin + "/ui/",
                "Sec-Fetch-Site": "same-origin",
            },
            json={"username": "admin", "password": "local-test-password-123"},
        )
        assert result.status_code == 403
