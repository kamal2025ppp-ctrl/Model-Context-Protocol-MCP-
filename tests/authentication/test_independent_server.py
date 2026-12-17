"""Opt-in cross-repository test using a reviewed local checkout, never live data."""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_gateway import ready, rpc
from test_policy_engine import add_security, login, operation, policy

from app.main import create_app
from app.policy_engine.opa import OpaEngine
from app.services import agents

ORIGIN = "http://127.0.0.1:8000"
PREFIX = "/api/v1"
BINDINGS = {
    "read_record": ("read", "record_id"),
    "search_records": ("read", "workspace_id"),
    "create_record": ("write", "record_id"),
    "update_record": ("write", "record_id"),
    "delete_record": ("write", "record_id"),
    "get_statistics": ("read", "workspace_id"),
    "generate_report": ("read", "workspace_id"),
}


def test_independent_server(auth_path, auth_db, tmp_path):
    configured = os.environ.get("MCP_SENTINEL_TOOL_SERVER_ROOT")
    if not configured:
        pytest.skip("Set MCP_SENTINEL_TOOL_SERVER_ROOT to the reviewed independent checkout")
    root = Path(configured).resolve(strict=True)
    isolated = tmp_path / "tool-server"
    isolated.mkdir()
    shutil.copytree(
        root / "tool_server",
        isolated / "tool_server",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    script = isolated / "server.py"
    shutil.copy2(root / "server.py", script)
    profile = tmp_path / "profiles.json"
    profile.write_text(
        json.dumps({"independent_tools": {"executable": sys.executable, "script": str(script)}}),
        encoding="utf-8",
    )
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Independent integration agent", owner)
    token = agents.issue(auth_db, owner, agent["id"])["credential"]
    app = create_app(auth_path, ORIGIN, profile)
    assert OpaEngine().executable is not None, "Install real OPA before cross-repository testing"
    with TestClient(app, base_url=ORIGIN) as client:
        h = login(client)
        add_security(client, h)
        response = client.post(
            PREFIX + "/servers",
            headers=h,
            json={"name": "Independent tools", "profile_key": "independent_tools"},
        )
        assert response.status_code == 201, response.text
        sid = response.json()["id"]
        response = client.post(f"{PREFIX}/servers/{sid}/connect", headers=h)
        assert response.status_code == 200, response.text
        h = login(client, "security")
        response = client.post(f"{PREFIX}/servers/{sid}/discover", headers=h)
        assert response.status_code == 200, response.text
        tools = {t["name"]: t for t in client.get(PREFIX + "/tools").json()["items"]}
        assert set(tools) == set(BINDINGS)
        rules = []
        for name, (action, arg) in BINDINGS.items():
            tool = tools[name]
            version = client.get(f"{PREFIX}/tools/{tool['id']}/definitions").json()["items"][0]
            response = client.post(
                f"{PREFIX}/definitions/{version['id']}/approve",
                headers=h,
                json={
                    "expected_hash": version["definition_hash"],
                    "note": "Isolated integration review",
                    "binding": {"action": action, "resource_argument": arg},
                },
            )
            assert response.status_code == 200, response.text
            if name in ("read_record", "get_statistics", "generate_report"):
                rules.append(
                    {
                        "agent_id": agent["id"],
                        "tool_name": tool["public_name"],
                        "definition_hash": version["definition_hash"],
                        "action": action,
                        "resource": "F001" if name == "read_record" else "LAB001",
                        "effect": "ALLOW",
                    }
                )
        draft = policy(client, h, rules)
        response = operation(client, h, draft, "activate")
        assert response.status_code == 200, response.text
        mcp = ready(client, token)
        visible = rpc(client, mcp, "tools/list").json()["result"]["tools"]
        assert {t["name"] for t in visible} == {
            tools[name]["public_name"]
            for name in ("read_record", "get_statistics", "generate_report")
        }

        def call(name, args):
            response = rpc(
                client, mcp, "tools/call", {"name": tools[name]["public_name"], "arguments": args}
            )
            assert response.status_code == 200, response.text
            return response.json()["result"]

        result = call("read_record", {"record_id": "F001"})
        assert not result["isError"], result
        assert result["structuredContent"]["value"] == "Inspection complete"
        result = call("get_statistics", {"workspace_id": "LAB001"})
        assert not result["isError"], result
        assert result["structuredContent"]["record_count"] == 3
        result = call("generate_report", {"workspace_id": "LAB001"})
        assert not result["isError"], result
        assert result["structuredContent"]["record_count"] == 3
        result = call("delete_record", {"record_id": "F001"})
        assert result["isError"]
        assert result["_meta"]["sentinelDecision"] == "DENY"
        unchanged = call("read_record", {"record_id": "F001"})
        assert unchanged["structuredContent"]["value"] == "Inspection complete"
        denied = auth_db.execute("SELECT count(*) FROM tool_calls WHERE decision='DENY'")
        assert denied.fetchone()[0] >= 1
        logged = auth_db.execute("SELECT count(*) FROM audit_logs WHERE call_id IS NOT NULL")
        assert logged.fetchone()[0] >= 5
