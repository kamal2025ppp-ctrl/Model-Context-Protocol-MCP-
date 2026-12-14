"""Maintenance permissions, bounded settings, snapshots and evidence retention."""

from contextlib import closing
from uuid import uuid4

from app.authentication.tokens import timestamp
from app.database.connection import connect
from app.discovery.definitions import fingerprint
from app.maintenance.restore import restore_safe
from app.policy_engine import store as policies
from app.services import agents

PREFIX = "/api/v1"
ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"


def login(client, username="admin"):
    response = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def change(client, h, values, revision=None):
    if revision is None:
        revision = client.get(PREFIX + "/settings").json()["revision"]
    return client.patch(
        PREFIX + "/settings",
        headers=h,
        json={"expected_revision": revision, "values": values},
    )


def test_settings_bounds_revision_and_roles(client, auth_db):
    assert client.get(PREFIX + "/settings").status_code == 401
    h = login(client)
    original = client.get(PREFIX + "/settings").json()
    assert len(original["items"]) == 12
    assert sum(item["editable"] for item in original["items"]) == 8
    assert change(client, h, {"tool_timeout_seconds": 11}).status_code == 422
    assert change(client, h, {"tool_timeout_seconds": True}).status_code == 422
    assert change(client, h, {"max_request_bytes": 1024}).status_code == 422
    assert change(client, h, {"arbitrary": 1}).status_code == 422
    assert change(client, {"Origin": ORIGIN}, {"tool_timeout_seconds": 4}).status_code == 403
    response = change(client, h, {"tool_timeout_seconds": 5, "retention_days": 30})
    assert response.status_code == 200, response.text
    assert response.json()["revision"] != original["revision"]
    assert change(client, h, {"tool_timeout_seconds": 6}, original["revision"]).status_code == 409
    row = auth_db.execute(
        "SELECT value_json,updated_by FROM system_settings WHERE key='tool_timeout_seconds'"
    ).fetchone()
    assert tuple(row) == ("5", 1)
    response = client.post(
        PREFIX + "/users",
        headers=h,
        json={
            "username": "security",
            "display_name": "Security",
            "password": PASSWORD,
            "role": "SECURITY_ADMIN",
        },
    )
    assert response.status_code == 201
    h = login(client, "security")
    assert client.get(PREFIX + "/settings").status_code == 403
    assert client.get(PREFIX + "/backups").status_code == 403
    assert client.get(PREFIX + "/maintenance/integrity").status_code == 403
    response = client.post(PREFIX + "/maintenance/retention", headers=h, json={"confirm": True})
    assert response.status_code == 403


def test_backup_rotation_and_safe_restore(client, auth_path, auth_db, tmp_path):
    h = login(client)
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Restore agent", owner)
    agents.issue(auth_db, owner, agent["id"])
    token_hash = auth_db.execute("SELECT token_hash FROM agents WHERE id=?", (agent["id"],))
    old_digest = token_hash.fetchone()[0]
    policy = policies.create(auth_db, owner, [])
    policies.activate(auth_db, owner, policy["id"], policy["policy_hash"], "DRAFT")
    assert client.get(PREFIX + "/maintenance/integrity").json()["status"] == "OK"
    assert change(client, h, {"daily_backup_count": 1}).status_code == 200
    assert client.post(PREFIX + "/backups", headers={"Origin": ORIGIN}).status_code == 403
    first = client.post(PREFIX + "/backups", headers=h)
    second = client.post(PREFIX + "/backups", headers=h)
    assert first.status_code == second.status_code == 201
    items = client.get(PREFIX + "/backups").json()["items"]
    assert len(items) == 2
    assert items[0]["size_bytes"] > 0
    assert "path" not in items[0]
    source = auth_path.parent / (auth_path.name + ".backups") / items[0]["id"]
    restored = restore_safe(source, tmp_path / "restored.sqlite3")
    with closing(connect(restored)) as db:
        assert db.execute("SELECT count(*) FROM users").fetchone()[0] == 1
        active_sessions = db.execute(
            "SELECT count(*) FROM admin_sessions WHERE revoked_at IS NULL"
        ).fetchone()[0]
        assert active_sessions == 0
        assert db.execute("SELECT token_hash FROM agents").fetchone()[0] != old_digest
        assert db.execute("SELECT status FROM security_policies").fetchone()[0] == "RETIRED"
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    response = client.post(PREFIX + "/backups/rotate", headers=h, json={"confirm": False})
    assert response.status_code == 422
    response = client.post(PREFIX + "/backups/rotate", headers=h, json={"confirm": True})
    assert response.json()["removed"] == 1
    assert client.get(PREFIX + "/backups").json()["total"] == 1
    assert auth_db.execute("SELECT status FROM security_policies").fetchone()[0] == "ACTIVE"


def test_retention_preserves_unresolved_evidence(client, auth_db):
    h = login(client)
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Retention agent", owner)
    old = timestamp(-100 * 86400)
    recent = timestamp()
    ids = []
    for created in (old, old, recent):
        call_id = str(uuid4())
        ids.append(call_id)
        auth_db.execute(
            """INSERT INTO tool_calls
            (id,agent_id,rpc_id,tool_name,arguments_hash,decision,execution_status,
            response_status,created_at,finished_at)
            VALUES (?,?,'1','fixture',?,'DENY','NOT_SENT','ERROR',?,?)""",
            (call_id, agent["id"], fingerprint({}), created, created),
        )
    auth_db.execute(
        """INSERT INTO security_events
        (call_id,event_type,severity,details_json,review_status,created_at)
        VALUES (?,'UNAUTHORIZED_TOOL_CALL','MEDIUM','{}','OPEN',?)""",
        (ids[1], old),
    )
    url = PREFIX + "/maintenance/retention"
    assert client.get(url).json()["candidates"]["calls"] == 1
    assert client.post(url, headers=h, json={"confirm": False}).status_code == 422
    response = client.post(url, headers=h, json={"confirm": True})
    assert response.status_code == 200, response.text
    assert response.json()["removed"]["calls"] == 1
    remaining = {row[0] for row in auth_db.execute("SELECT id FROM tool_calls")}
    assert remaining == {ids[1], ids[2]}
    assert auth_db.execute("SELECT count(*) FROM security_events").fetchone()[0] == 1
    assert client.get(PREFIX + "/backups").json()["total"] == 1
    count = auth_db.execute(
        "SELECT count(*) FROM audit_logs WHERE event_code='RETENTION_RUN'"
    ).fetchone()[0]
    assert count == 1
