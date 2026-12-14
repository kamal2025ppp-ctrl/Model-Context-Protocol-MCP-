"""Analytics counts, empty states, report boundaries and access control."""

from uuid import uuid4

import pytest

from app.discovery import store as discovery
from app.discovery.definitions import fingerprint, inspect_definition
from app.services import agents

PREFIX = "/api/v1"
ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
WINDOW = {"start": "2026-01-01T00:00:00Z", "end": "2026-01-04T00:00:00Z"}


def login(client, username="admin"):
    response = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def add_user(client, headers, username, role):
    response = client.post(
        PREFIX + "/users",
        headers=headers,
        json={
            "username": username,
            "display_name": username,
            "password": PASSWORD,
            "role": role,
        },
    )
    assert response.status_code == 201


@pytest.fixture
def activity_data(auth_db):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Analytics fixture", owner)
    server = auth_db.execute(
        """INSERT INTO mcp_servers(name,profile_key,protocol_version,is_enabled)
        VALUES ('Analytics server','fixture','2025-11-25',1)"""
    ).lastrowid
    definition = inspect_definition(
        {
            "name": "read_record",
            "inputSchema": {
                "type": "object",
                "properties": {"record_id": {"type": "integer"}},
                "required": ["record_id"],
            },
        }
    )
    discovery.synchronize(auth_db, owner, server, [definition])
    tool = discovery.list_tools(auth_db, 0, 1)["items"][0]
    version = discovery.definitions(auth_db, tool["id"], 0, 1)["items"][0]
    call_ids = []
    for decision, execution, response, ms, date, known in (
        ("ALLOW", "SUCCEEDED", "RELEASED", 10, "2026-01-01", True),
        ("ALLOW", "SUCCEEDED", "BLOCKED", 30, "2026-01-01", True),
        ("DENY", "NOT_SENT", "ERROR", 20, "2026-01-03", False),
        ("REQUIRE_APPROVAL", "NOT_SENT", "ERROR", None, "2026-01-03", True),
        ("DENY", "NOT_SENT", "ERROR", 500, "2026-01-04", True),
    ):
        call_id = str(uuid4())
        call_ids.append(call_id)
        auth_db.execute(
            """INSERT INTO tool_calls
            (id,agent_id,rpc_id,tool_name,definition_id,arguments_hash,
            decision,execution_status,response_status,created_at,processing_ms)
            VALUES (?,?,'1',?,?,?,?,?,?,?,?)""",
            (
                call_id,
                agent["id"],
                tool["public_name"] if known else "unregistered_sensitive_name",
                version["id"] if known else None,
                fingerprint({"secret": "not-for-export"}),
                decision,
                execution,
                response,
                date + "T00:00:00.000Z",
                ms,
            ),
        )
    auth_db.execute(
        """INSERT INTO security_events
        (call_id,event_type,severity,details_json,review_status,created_at)
        VALUES (?,'RESPONSE_BLOCKED','HIGH','{}','OPEN','2026-01-01T00:00:00.000Z')""",
        (call_ids[1],),
    )
    return tool["id"], agent["id"]


def test_empty_dashboard(client):
    assert client.get(PREFIX + "/dashboard/overview").status_code == 401
    login(client)
    response = client.get(PREFIX + "/dashboard/overview", params=WINDOW)
    assert response.status_code == 200, response.text
    item = response.json()
    assert item["inventory"]["users"] == 1
    assert item["calls"]["total_calls"] == 0
    assert item["calls"]["denial_rate"] is None
    assert item["performance"]["sample_count"] == 0
    assert item["performance"]["p95_ms"] is None
    assert item["security"]["total_events"] == 0
    response = client.get(PREFIX + "/dashboard/charts", params=WINDOW)
    assert len(response.json()["items"]) == 3
    assert all(row["calls"] == 0 for row in response.json()["items"])


def test_aggregates_and_date_boundaries(client, activity_data):
    login(client)
    response = client.get(PREFIX + "/dashboard/overview", params=WINDOW)
    assert response.status_code == 200, response.text
    item = response.json()
    calls = item["calls"]
    assert calls["total_calls"] == 4
    assert calls["decisions"] == {"ALLOW": 2, "DENY": 1, "REQUIRE_APPROVAL": 1, "PENDING": 0}
    assert calls["execution"]["SUCCEEDED"] == 2
    assert calls["responses"]["BLOCKED"] == 1
    assert calls["denial_rate"] == 0.25
    assert item["performance"]["sample_count"] == 3
    assert item["performance"]["mean_ms"] == 20
    assert item["performance"]["p95_ms"] == 30
    assert item["security"]["severity"]["HIGH"] == 1
    rows = client.get(PREFIX + "/dashboard/charts", params=WINDOW).json()["items"]
    assert [row["calls"] for row in rows] == [2, 0, 2]
    assert [row["events"] for row in rows] == [1, 0, 0]
    assert [row["blocked_responses"] for row in rows] == [1, 0, 0]
    response = client.get(PREFIX + "/reports/tools", params=WINDOW)
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == activity_data[0]
    assert response.json()["items"][0]["calls"] == 3
    response = client.get(PREFIX + "/reports/agents", params=WINDOW)
    assert response.json()["items"][0]["id"] == activity_data[1]
    assert response.json()["items"][0]["calls"] == 4
    assert "unregistered_sensitive_name" not in response.text
    response = client.get(PREFIX + "/reports/tools", params={**WINDOW, "offset": 1})
    assert response.json()["items"] == []
    assert response.json()["total"] == 1


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-01-01"},
        {"start": "2026-01-02T00:00:00Z", "end": "2026-01-01T00:00:00Z"},
        {"start": "2026-01-01T00:00:00Z", "end": "2026-05-01T00:00:00Z"},
    ],
)
def test_invalid_period(client, params):
    login(client)
    assert client.get(PREFIX + "/reports/security", params=params).status_code == 422


def test_report_roles_export_and_status(client, activity_data):
    headers = login(client)
    add_user(client, headers, "security", "SECURITY_ADMIN")
    add_user(client, headers, "auditor", "AUDITOR")
    add_user(client, headers, "approver", "APPROVER")
    status = client.get(PREFIX + "/dashboard/system-status").json()
    assert status["database"] == "READABLE"
    assert status["policy"]["status"] == "NO_VALID_ACTIVE_POLICY"
    assert status["opa_live_probe"] is False
    assert status["servers"]["DISCONNECTED"] == 1
    assert client.get(PREFIX + "/dashboard/activity").status_code == 200
    assert client.get(PREFIX + "/reports/export?kind=tools").status_code == 403
    login(client, "security")
    assert client.get(PREFIX + "/dashboard/overview", params=WINDOW).status_code == 200
    login(client, "approver")
    assert client.get(PREFIX + "/reports/tools", params=WINDOW).status_code == 403
    assert client.get(PREFIX + "/dashboard/overview").status_code == 403
    login(client, "auditor")
    assert client.get(PREFIX + "/dashboard/overview").status_code == 403
    response = client.get(PREFIX + "/reports/export", params={**WINDOW, "kind": "tools"})
    assert response.status_code == 200, response.text
    assert "attachment" in response.headers["Content-Disposition"]
    assert response.json()["items"][0]["calls"] == 3
    for forbidden in ("arguments_hash", "not-for-export", "unregistered_sensitive_name"):
        assert forbidden not in response.text
    assert client.get(PREFIX + "/reports/unknown").status_code == 422
