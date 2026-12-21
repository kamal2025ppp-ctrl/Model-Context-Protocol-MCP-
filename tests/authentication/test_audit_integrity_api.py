"""The verification route is session-bound, CSRF-protected and redacted."""

from fastapi.testclient import TestClient

from app.authentication.passwords import hash_password
from app.main import create_app
from app.services import users

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
PATH = "/api/v1/audit/integrity"


def test_audit_integrity_route(auth_path, auth_db):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    for username, role in (("reviewer", "APPROVER"), ("audit-reader", "AUDITOR")):
        users.create_user(auth_db, owner, username, username, hash_password(PASSWORD), role)
    app = create_app(auth_path, ORIGIN)
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.post(PATH, headers={"Origin": ORIGIN}).status_code == 401

        def login(username):
            client.cookies.clear()
            response = client.post(
                "/api/v1/auth/login",
                headers={"Origin": ORIGIN},
                json={"username": username, "password": PASSWORD},
            )
            assert response.status_code == 200
            return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}

        headers = login("reviewer")
        assert client.post(PATH, headers=headers).status_code == 403
        headers = login("audit-reader")
        assert client.post(PATH, headers={"Origin": ORIGIN}).status_code == 403
        result = client.post(PATH, headers=headers)
        assert result.status_code == 200
        assert result.json()["status"] == "VALID"
        assert result.json()["anchored"] is False
        auth_db.execute("DROP TRIGGER audit_log_protect_update")
        for _ in range(2):
            result = client.post(PATH, headers=headers)
            assert result.status_code == 200
            assert result.json()["status"] == "INVALID"
            assert set(result.json()) == {"status", "checked_entries", "checked_at", "anchored"}
        event = auth_db.execute(
            "SELECT severity,details_json FROM security_events "
            "WHERE event_type='AUDIT_INTEGRITY_FAILED'"
        ).fetchall()
        assert len(event) == 1
        assert event[0]["severity"] == "HIGH"
        assert event[0]["details_json"] == '{"reason":"AUDIT_SCHEMA_CHANGED"}'
