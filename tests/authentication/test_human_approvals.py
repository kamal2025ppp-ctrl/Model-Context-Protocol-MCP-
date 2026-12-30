"""Approval lifecycle and atomic single-use integration regressions."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.approvals import store
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.database.manager import Database
from app.discovery import store as discovery
from app.discovery.definitions import fingerprint, inspect_definition
from app.gateway.threat_response import contain
from app.main import create_app
from app.maintenance import retention
from app.policy_engine import store as policies
from app.schemas.discovery import Approve
from app.services import agents

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
PREFIX = "/api/v1"


@pytest.fixture
def pending(auth_path):
    with Database(auth_path).session(write=True) as db:
        owner = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
        db.execute(
            """INSERT INTO users (role_id,username,display_name,password_hash,is_active,created_at)
            SELECT r.id,'review-fixture','Independent reviewer',u.password_hash,1,?
            FROM roles r JOIN users u ON u.id=? WHERE r.code='APPROVER'""",
            (timestamp(), owner),
        )
        agent = agents.create_agent(db, owner, "Approval agent", owner)
        agents.issue(db, owner, agent["id"])
        server = db.execute(
            """INSERT INTO mcp_servers(name,profile_key,protocol_version,is_enabled)
            VALUES ('Approval server','fixture','2025-11-25',1)"""
        ).lastrowid
        definition = inspect_definition(
            {
                "name": "update_record",
                "inputSchema": {
                    "type": "object",
                    "properties": {"record_id": {"type": "integer"}},
                    "required": ["record_id"],
                },
            }
        )
        discovery.synchronize(db, owner, server, [definition])
        tool = discovery.list_tools(db, 0, 1)["items"][0]
        version = discovery.definitions(db, tool["id"], 0, 1)["items"][0]
        discovery.review(
            db,
            owner,
            version["id"],
            Approve(
                expected_hash=definition.digest,
                note="Reviewed",
                binding={"action": "write", "resource_argument": "record_id"},
            ),
            True,
        )
        policy = policies.create(db, owner, [])
        policies.activate(db, owner, policy["id"], policy["policy_hash"], "DRAFT")
        call_id = str(uuid4())
        context = {
            "agent_id": agent["id"],
            "tool_name": tool["public_name"],
            "definition_id": version["id"],
            "policy_id": policy["id"],
            "arguments_hash": fingerprint({"record_id": 1}),
            "resource_key": fingerprint("1"),
            "action": "write",
        }
        db.execute(
            """INSERT INTO tool_calls
            (id,agent_id,rpc_id,tool_name,definition_id,policy_id,arguments_hash,
            resource_key,action,decision,reason_code,execution_status,response_status,created_at,
            arguments_safe_json)
            VALUES (?,?,'1',?,?,?,?,?,?,'REQUIRE_APPROVAL','APPROVAL_REQUIRED',
            'NOT_SENT','ERROR',?,?)""",
            (call_id, *context.values(), timestamp(), store.safe_summary({"record_id": 1}, "1")),
        )
        item = store.create(db, call_id, agent["id"])
        return item, context, owner, server


def test_review_requires_approver_role(client, pending):
    item, _, _, _ = pending
    h = {"Origin": ORIGIN}
    response = client.post(
        PREFIX + "/auth/login", headers=h, json={"username": "admin", "password": PASSWORD}
    )
    assert response.status_code == 200
    h["X-CSRF-Token"] = client.cookies["sentinel_csrf"]
    for name, role in (("approver", "APPROVER"), ("security", "SECURITY_ADMIN")):
        response = client.post(
            PREFIX + "/users",
            headers=h,
            json={"username": name, "display_name": name, "password": PASSWORD, "role": role},
        )
        assert response.status_code == 201
    url = f"{PREFIX}/approvals/{item['id']}"
    assert client.get(url).status_code == 403
    assert client.get(PREFIX + "/approvals/my-decisions").status_code == 403
    for name in ("security", "approver"):
        response = client.post(
            PREFIX + "/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": name, "password": PASSWORD},
        )
        assert response.status_code == 200
        h["X-CSRF-Token"] = client.cookies["sentinel_csrf"]
        response = client.get(url)
        assert response.status_code == 200
        assert response.json()["arguments_safe"]["resource"] == "1"
        response = client.post(url + "/approve", headers=h, json={"note": "Reviewed"})
        assert response.status_code == (200 if name == "approver" else 403)
    assert response.json()["status"] == "APPROVED"
    assert client.get(PREFIX + "/approvals?status=APPROVED").json()["total"] == 1
    assert client.get(PREFIX + "/approvals/stats").json()["APPROVED"] == 1
    own = client.get(PREFIX + "/approvals/my-decisions").json()
    assert own["total"] == 1
    assert own["items"][0]["approval_id"] == item["id"]
    assert own["items"][0]["status"] == "APPROVED"
    response = client.post(url + "/revoke", headers=h, json={"note": "Withdrawn"})
    assert response.status_code == 200
    assert client.get(url).json()["status"] == "INVALIDATED"
    own = client.get(PREFIX + "/approvals/my-decisions?limit=1").json()
    assert own["total"] == 2
    assert own["items"][0]["status"] == "INVALIDATED"
    assert (
        client.get(PREFIX + "/approvals/my-decisions?offset=1&limit=1").json()["items"][0]["status"]
        == "APPROVED"
    )


def reviewer(db):
    return db.execute("SELECT id FROM users WHERE username='review-fixture'").fetchone()[0]


def test_mismatched_and_replayed_approval(auth_path, pending):
    item, context, owner, _ = pending
    with Database(auth_path).session(write=True) as db:
        store.review(db, reviewer(db), item["id"], "Reviewed", "APPROVED")
        with pytest.raises(AuthError, match="APPROVAL_CONTEXT_CHANGED"):
            store.consume(db, item["id"], {**context, "arguments_hash": "0" * 64})
        assert store.detail(db, item["id"])["status"] == "APPROVED"
        store.consume(db, item["id"], context)
        assert store.detail(db, item["id"])["status"] == "CONSUMED"
        with pytest.raises(AuthError, match="APPROVAL_CONSUMED"):
            store.consume(db, item["id"], context)


def test_expired_and_rejected_requests(auth_path, pending):
    item, context, owner, _ = pending
    with Database(auth_path).session(write=True) as db:
        store.review(db, reviewer(db), item["id"], "Rejected", "REJECTED")
        with pytest.raises(AuthError, match="APPROVAL_REJECTED"):
            store.consume(db, item["id"], context)
        db.execute(
            "UPDATE approval_requests SET status='PENDING',expires_at=? WHERE id=?",
            (timestamp(-1), item["id"]),
        )
        assert store.detail(db, item["id"])["status"] == "EXPIRED"
        with pytest.raises(AuthError, match="APPROVAL_NOT_REVIEWABLE"):
            store.review(db, reviewer(db), item["id"], "Too late", "APPROVED")
        assert store.expire(db) == 1


def test_concurrent_consumption(auth_path, pending):
    item, context, owner, _ = pending
    database = Database(auth_path)
    with database.session(write=True) as db:
        store.review(db, reviewer(db), item["id"], "Reviewed", "APPROVED")

    def retry():
        try:
            with database.session(write=True) as db:
                store.consume(db, item["id"], context)
            return True
        except AuthError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: retry(), range(2)))
    assert sorted(results) == [False, True]


def test_rotation_invalidates_approval(auth_path, pending):
    item, context, owner, _ = pending
    with Database(auth_path).session(write=True) as db:
        store.review(db, reviewer(db), item["id"], "Reviewed", "APPROVED")
        agents.issue(db, owner, context["agent_id"])
        assert store.detail(db, item["id"])["status"] == "INVALIDATED"
        with pytest.raises(AuthError, match="APPROVAL_INVALIDATED"):
            store.consume(db, item["id"], context)


def test_dashboard_approval_requires_original_live_session(client, auth_db, pending):
    item, context, owner, _ = pending
    db = auth_db
    with pytest.raises(AuthError, match="SELF_APPROVAL_FORBIDDEN"):
        store.review(db, owner, item["id"], "Own request", "APPROVED")
    for _ in range(2):
        response = client.post(
            PREFIX + "/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "admin", "password": PASSWORD},
        )
        assert response.status_code == 200
    first, second = [row[0] for row in db.execute("SELECT id FROM admin_sessions ORDER BY id")]
    db.execute("UPDATE agents SET expires_at=?", (timestamp(-60),))
    with pytest.raises(AuthError, match="APPROVAL_CONTEXT_CHANGED"):
        store.review(db, reviewer(db), item["id"], "Expired bearer", "APPROVED")
    db.execute("DELETE FROM approval_requests WHERE id=?", (item["id"],))
    request = store.create(db, item["call_id"], context["agent_id"], dashboard_session=first)
    assert "dashboard_session_id" not in request
    key = request["id"]
    store.review(db, reviewer(db), key, "Independent review", "APPROVED")
    for wrong in (None, second):
        with pytest.raises(AuthError, match="APPROVAL_CONTEXT_CHANGED"):
            store.consume(db, key, context, dashboard_session=wrong)
    db.execute("UPDATE admin_sessions SET revoked_at=? WHERE id=?", (timestamp(), first))
    with pytest.raises(AuthError, match="APPROVAL_CONTEXT_CHANGED"):
        store.consume(db, key, context, dashboard_session=first)
    assert store.detail(db, key)["status"] == "APPROVED"
    db.execute("UPDATE admin_sessions SET expires_at='2020-01-01' WHERE id=?", (first,))
    assert first not in retention.candidates(db)["sessions"]
    db.execute("DELETE FROM approval_requests WHERE id=?", (key,))
    assert first in retention.candidates(db)["sessions"]


def test_requester_status_is_read_only_and_session_bound(auth_path, pending):
    item, context, _, _ = pending
    database = Database(auth_path)
    app = create_app(auth_path, ORIGIN, demo_mode=True)
    base = f"{PREFIX}/chat/{context['agent_id']}"
    status = base + "/approval-status"

    def connect(client):
        login = client.post(
            PREFIX + "/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "admin", "password": PASSWORD},
        )
        assert login.status_code == 200
        headers = {
            "Origin": ORIGIN,
            "X-CSRF-Token": client.cookies["sentinel_csrf"],
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        }
        init = client.post(
            base + "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )
        assert init.status_code == 200
        headers["Mcp-Session-Id"] = init.headers["Mcp-Session-Id"]
        initialized = client.post(
            base + "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert initialized.status_code == 202
        return headers

    # The fixture is already initialized; no tool server is needed for status reads.
    with closing(TestClient(app, base_url=ORIGIN)) as first:
        headers = connect(first)
        with database.session(write=True) as db:
            session = db.execute("SELECT id FROM admin_sessions").fetchone()[0]
            db.execute("DELETE FROM approval_requests WHERE id=?", (item["id"],))
            bound = store.create(
                db, item["call_id"], context["agent_id"], dashboard_session=session
            )
            key = bound["id"]
        body = {"ids": [key, str(uuid4())]}
        result = first.post(status, headers=headers, json=body)
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        assert result.json() == {"statuses": {key: "PENDING"}}
        assert first.post(status, headers=headers, json={"ids": [key] * 17}).status_code == 422
        assert first.post(status, headers=headers, json={"ids": []}).status_code == 422
        assert first.post(status, headers=headers, json={"ids": ["bad"]}).status_code == 422
        bad_csrf = first.post(status, headers={**headers, "X-CSRF-Token": "bad"}, json=body)
        assert bad_csrf.status_code == 403
        with closing(TestClient(app, base_url=ORIGIN)) as second:
            other = connect(second)
            assert second.post(status, headers=other, json=body).json() == {"statuses": {}}
            wrong_session = second.post(
                status, headers={**other, "Mcp-Session-Id": headers["Mcp-Session-Id"]}, json=body
            )
            assert wrong_session.status_code == 404
        with database.session(write=True) as db:
            store.review(db, reviewer(db), key, "Verified", "APPROVED")
        result = first.post(status, headers=headers, json=body)
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        assert result.json() == {"statuses": {key: "APPROVED"}}
        with database.session(write=True) as db:
            assert store.detail(db, key)["status"] == "APPROVED"
            db.execute("UPDATE approval_requests SET expires_at=? WHERE id=?", (timestamp(-1), key))
        result = first.post(status, headers=headers, json=body)
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        assert result.json() == {"statuses": {key: "EXPIRED"}}
        with database.session() as db:
            assert (
                db.execute("SELECT status FROM approval_requests WHERE id=?", (key,)).fetchone()[0]
                == "APPROVED"
            )
            assert db.execute("SELECT count(*) FROM tool_calls").fetchone()[0] == 1
        assert first.post(PREFIX + "/auth/logout", headers=headers).status_code in {200, 204}
        assert first.post(status, headers=headers, json=body).status_code == 401


@pytest.mark.parametrize("approved", [True, False])
def test_hold_invalidates_live_approvals(auth_db, pending, monkeypatch, approved):
    monkeypatch.setenv("MCP_SENTINEL_AUTO_CONTAIN", "1")
    item, ctx, _, _ = pending
    if approved:
        store.review(auth_db, reviewer(auth_db), item["id"], "Reviewed", "APPROVED")
    auth_db.execute("UPDATE response_rules SET threshold=2")
    for index in range(2):
        call = str(uuid4())
        auth_db.execute(
            """INSERT INTO tool_calls
            (id,agent_id,rpc_id,tool_name,arguments_hash,decision,reason_code,execution_status,
            response_status,created_at)
            VALUES (?,?,'1','missing',?,'DENY','TOOL_NOT_AVAILABLE','NOT_SENT','ERROR',?)""",
            (call, ctx["agent_id"], "0" * 64, timestamp()),
        )
        result = {"decision": "DENY", "call_id": call, "reason": "TOOL_NOT_AVAILABLE"}
        assert contain(auth_db, ctx["agent_id"], result) == bool(index)
    assert store.detail(auth_db, item["id"])["status"] == "INVALIDATED"
