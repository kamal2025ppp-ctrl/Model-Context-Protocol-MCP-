import json

import pytest
from fastapi.testclient import TestClient

from app.authentication.bootstrap import bootstrap_admin
from app.authentication.errors import AuthError
from app.authentication.passwords import hash_password
from app.authentication.rate_limit import LoginLimiter
from app.authentication.tokens import timestamp, token_hash
from app.database.initializer import initialize
from app.database.manager import Database
from app.main import create_app

PREFIX = "/api/v1/auth"
ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
ORIGIN_HEADER = {"Origin": ORIGIN}


def login(client, username="admin", password=PASSWORD):
    return client.post(
        PREFIX + "/login",
        headers=ORIGIN_HEADER,
        json={"username": username, "password": password},
    )


def mutation_headers(client):
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def test_no_default_account(tmp_path):
    path = tmp_path / "empty.sqlite3"
    initialize(path)
    with Database(path).session() as db:
        assert db.execute("SELECT count(*) FROM users").fetchone()[0] == 0
    with TestClient(create_app(path, ORIGIN), base_url=ORIGIN) as client:
        assert login(client).status_code == 401


def test_bootstrap_is_one_time(auth_path):
    with pytest.raises(RuntimeError, match="already closed"):
        bootstrap_admin(Database(auth_path), "other", "Other", PASSWORD)


def test_login_and_cookie_storage(client, auth_db):
    response = login(client)
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "SYSTEM_ADMIN"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "same-origin"
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(value for value in cookies if value.startswith("sentinel_session="))
    csrf_cookie = next(value for value in cookies if value.startswith("sentinel_csrf="))
    assert "httponly" in session_cookie.lower()
    assert "samesite=strict" in session_cookie.lower()
    assert "max-age=1800" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    session = client.cookies["sentinel_session"]
    csrf = client.cookies["sentinel_csrf"]
    row = auth_db.execute("SELECT * FROM admin_sessions").fetchone()
    assert row["token_hash"] == token_hash(session)
    assert row["csrf_hash"] == token_hash(csrf)
    assert row["expires_at"] > timestamp()
    assert session not in response.text
    assert csrf not in response.text
    assert PASSWORD not in response.text
    assert client.get(PREFIX + "/me").json()["username"] == "admin"
    logs = json.dumps([dict(x) for x in auth_db.execute("SELECT * FROM audit_logs")])
    assert all(secret not in logs for secret in (PASSWORD, session, csrf))


def test_https_cookies_secure(auth_path):
    origin = "https://127.0.0.1:8000"
    with TestClient(create_app(auth_path, origin), base_url=origin) as client:
        response = client.post(
            PREFIX + "/login",
            headers={"Origin": origin},
            json={"username": "admin", "password": PASSWORD},
        )
        assert response.status_code == 200
        assert all("; secure" in x.lower() for x in response.headers.get_list("set-cookie"))
        assert client.get(PREFIX + "/me").status_code == 200


def test_invalid_login_generic_and_audited(client, auth_db):
    wrong = login(client, password="wrong-password")
    unknown = login(client, username="unknown")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"error": "INVALID_CREDENTIALS"}
    assert "sentinel_session" not in client.cookies
    count = auth_db.execute(
        "SELECT count(*) FROM audit_logs WHERE event_code='LOGIN' AND outcome='DENIED'"
    ).fetchone()[0]
    assert count == 2


def test_origin_host_and_payload_validation(client):
    body = {"username": "admin", "password": PASSWORD}
    assert client.post(PREFIX + "/login", json=body).status_code == 403
    response = client.post(
        PREFIX + "/login", json=body, headers={"Origin": "https://example.invalid"}
    )
    assert response.status_code == 403
    response = client.post(
        PREFIX + "/login", json=body, headers={"Host": "example.invalid", **ORIGIN_HEADER}
    )
    assert response.status_code == 400
    body["password"] = "secret-" + "a" * 128
    response = client.post(PREFIX + "/login", json=body, headers=ORIGIN_HEADER)
    assert response.status_code == 422
    assert body["password"] not in response.text
    assert response.json() == {"error": "INVALID_REQUEST"}
    response = client.post(
        PREFIX + "/login",
        headers={**ORIGIN_HEADER, "Content-Type": "application/json"},
        content=b"x" * 65537,
    )
    assert response.status_code == 413


def test_csrf_logout_and_revocation(client, auth_db):
    assert login(client).status_code == 200
    original = client.cookies["sentinel_session"]
    assert client.post(PREFIX + "/logout", headers=ORIGIN_HEADER).status_code == 403
    wrong = {**ORIGIN_HEADER, "X-CSRF-Token": "a" * 43}
    assert client.post(PREFIX + "/logout", headers=wrong).status_code == 403
    assert client.get(PREFIX + "/me").status_code == 200
    assert client.post(PREFIX + "/logout", headers=mutation_headers(client)).status_code == 200
    assert client.get(PREFIX + "/me").status_code == 401
    client.cookies.set("sentinel_session", original)
    assert client.get(PREFIX + "/me").status_code == 401
    row = auth_db.execute("SELECT revoked_at FROM admin_sessions").fetchone()
    assert row[0] is not None


def test_expired_and_disabled_sessions(client, auth_db):
    assert login(client).status_code == 200
    auth_db.execute("UPDATE admin_sessions SET expires_at=?", (timestamp(-1),))
    assert client.get(PREFIX + "/me").status_code == 401
    assert login(client).status_code == 200
    auth_db.execute("UPDATE users SET is_active=0")
    assert client.get(PREFIX + "/me").status_code == 401
    assert login(client).status_code == 401


def test_session_listing_and_self_revocation(client):
    assert client.get(PREFIX + "/sessions").status_code == 401
    assert login(client).status_code == 200
    assert login(client).status_code == 200
    response = client.get(PREFIX + "/sessions?limit=1")
    assert response.status_code == 200
    listing = response.json()
    assert listing["total"] == 2
    assert len(listing["items"]) == 1
    item = listing["items"][0]
    assert item["current"] and item["active"]
    assert "token_hash" not in item
    assert "csrf_hash" not in item
    sid = item["id"]
    response = client.delete(f"{PREFIX}/sessions/{sid}", headers=mutation_headers(client))
    assert response.status_code == 200
    assert client.get(PREFIX + "/me").status_code == 401


def test_other_user_session_permission(client, auth_db, auth_path):
    assert login(client).status_code == 200
    admin_session = client.get(PREFIX + "/sessions").json()["items"][0]["id"]
    role = auth_db.execute("SELECT id FROM roles WHERE code='AUDITOR'").fetchone()[0]
    auth_db.execute(
        """INSERT INTO users (role_id,username,display_name,password_hash,is_active,created_at)
        VALUES (?, 'auditor', 'Test auditor', ?, 1, ?)""",
        (role, hash_password(PASSWORD), timestamp()),
    )
    with TestClient(create_app(auth_path, ORIGIN), base_url=ORIGIN) as other:
        assert login(other, "auditor").status_code == 200
        own = other.get(PREFIX + "/sessions").json()
        assert own["total"] == 1
        auditor_session = own["items"][0]["id"]
        response = other.delete(
            f"{PREFIX}/sessions/{admin_session}", headers=mutation_headers(other)
        )
        assert response.status_code == 404
        assert client.get(PREFIX + "/me").status_code == 200
        response = client.delete(
            f"{PREFIX}/sessions/{auditor_session}", headers=mutation_headers(client)
        )
        assert response.status_code == 200
        assert other.get(PREFIX + "/me").status_code == 401


def test_password_change_revokes_all_sessions(client, auth_path, auth_db):
    assert login(client).status_code == 200
    new_password = "new-local-test-password-456"
    with TestClient(create_app(auth_path, ORIGIN), base_url=ORIGIN) as other:
        assert login(other).status_code == 200
        path = PREFIX + "/change-password"
        headers = mutation_headers(client)
        response = client.post(
            path,
            headers=headers,
            json={"current_password": "incorrect", "new_password": new_password},
        )
        assert response.status_code == 401
        assert client.get(PREFIX + "/me").status_code == 200
        response = client.post(
            path,
            headers=headers,
            json={"current_password": PASSWORD, "new_password": new_password},
        )
        assert response.status_code == 200
        assert client.get(PREFIX + "/me").status_code == 401
        assert other.get(PREFIX + "/me").status_code == 401
    assert login(client).status_code == 401
    assert login(client, password=new_password).status_code == 200
    logs = json.dumps([dict(x) for x in auth_db.execute("SELECT * FROM audit_logs")])
    assert PASSWORD not in logs and new_password not in logs


def test_login_rate_limit(client):
    client.app.state.login_limiter = LoginLimiter(per_ip=2, total=3)
    assert login(client, password="wrong-password").status_code == 401
    assert login(client, password="wrong-password").status_code == 401
    response = login(client)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_invalid_session_configuration_fails_closed(client, auth_db):
    auth_db.execute(
        "UPDATE system_settings SET value_json='9999' WHERE key='admin_session_ttl_seconds'"
    )
    assert login(client).status_code == 503
    assert auth_db.execute("SELECT count(*) FROM admin_sessions").fetchone()[0] == 0


def test_health_and_openapi(client):
    assert client.get("/api/v1/health").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert PREFIX + "/login" in paths
    assert PREFIX + "/sessions/{session_id}" in paths
    assert "/mcp" in paths
    assert client.get("/mcp").status_code == 401


def test_scoped_browser_sessions_are_independent(client, auth_db):
    first, second = "a" * 32, "b" * 32
    role = auth_db.execute("SELECT id FROM roles WHERE code='APPROVER'").fetchone()[0]
    auth_db.execute(
        """INSERT INTO users (role_id,username,display_name,password_hash,is_active,created_at)
        VALUES (?, 'reviewer', 'Test reviewer', ?, 1, ?)""",
        (role, hash_password(PASSWORD), timestamp()),
    )

    def sign_in(context, username):
        return client.post(
            PREFIX + "/login",
            headers={**ORIGIN_HEADER, "X-Sentinel-Context": context},
            json={"username": username, "password": PASSWORD},
        )

    def headers(context):
        return {**ORIGIN_HEADER, "X-Sentinel-Context": context}

    assert sign_in(first, "admin").status_code == 200
    original_token = client.cookies[f"sentinel_session_{first}"]
    assert sign_in(second, "reviewer").status_code == 200
    assert client.get(PREFIX + "/me", headers=headers(first)).json()["username"] == "admin"
    assert client.get(PREFIX + "/me", headers=headers(second)).json()["username"] == "reviewer"
    assert client.get("/api/v1/users", headers=headers(second)).status_code == 403
    assert client.get("/api/v1/users", headers=headers(first)).status_code == 200
    assert client.get(PREFIX + "/me").status_code == 401
    assert client.get(PREFIX + "/me", headers=headers("c" * 32)).status_code == 401
    assert client.get(PREFIX + "/me", headers=headers("invalid")).status_code == 400
    duplicate = client.get(
        PREFIX + "/me",
        headers=[("X-Sentinel-Context", first), ("X-Sentinel-Context", second)],
    )
    assert duplicate.status_code == 400
    wrong_csrf = client.post(
        PREFIX + "/logout",
        headers={**headers(first), "X-CSRF-Token": client.cookies[f"sentinel_csrf_{second}"]},
    )
    assert wrong_csrf.status_code == 403

    # Reauthentication in the same context invalidates that token, not the reviewer.
    assert sign_in(first, "admin").status_code == 200
    old_session = auth_db.execute(
        "SELECT revoked_at FROM admin_sessions WHERE token_hash=?", (token_hash(original_token),)
    ).fetchone()
    assert old_session[0] is not None
    logout = client.post(
        PREFIX + "/logout",
        headers={**headers(first), "X-CSRF-Token": client.cookies[f"sentinel_csrf_{first}"]},
    )
    assert logout.status_code == 200
    assert client.get(PREFIX + "/me", headers=headers(first)).status_code == 401
    assert client.get(PREFIX + "/me", headers=headers(second)).status_code == 200


def test_explicit_context_never_falls_back_to_legacy_cookie(client):
    assert login(client).status_code == 200
    assert client.get(PREFIX + "/me", headers={"X-Sentinel-Context": "a" * 32}).status_code == 401
    assert client.get(PREFIX + "/me").status_code == 200


def test_login_rate_limit_across_addresses_for_same_account():
    limiter = LoginLimiter(per_ip=10, total=60, per_account=2)
    limiter.check("first", "admin")
    limiter.check("second", " ADMIN ")
    with pytest.raises(AuthError) as captured:
        limiter.check("third", "admin")
    assert captured.value.status == 429
    limiter.check("third", "reviewer")
