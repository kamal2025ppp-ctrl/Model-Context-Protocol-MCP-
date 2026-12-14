from contextlib import closing

import pytest

from app.database.connection import connect
from app.database.initializer import initialize


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "sentinel.sqlite3"
    initialize(path)
    return path


@pytest.fixture
def db(database_path):
    with closing(connect(database_path)) as connection:
        yield connection


@pytest.fixture
def records(db):
    now = "2026-01-01T00:00:00Z"
    role = db.execute("SELECT id FROM roles WHERE code = 'SYSTEM_ADMIN'").fetchone()[0]
    user = db.execute(
        """INSERT INTO users
        (role_id, username, display_name, password_hash, is_active, created_at)
        VALUES (?, 'fixture', 'Fixture', 'test-only', 1, ?)""",
        (role, now),
    ).lastrowid
    agent = db.execute(
        """INSERT INTO agents (owner_id, name, token_hash, expires_at, is_active, created_at)
        VALUES (?, 'fixture-agent', ?, ?, 1, ?)""",
        (user, "a" * 64, now, now),
    ).lastrowid
    server = db.execute(
        """INSERT INTO mcp_servers (name, profile_key, protocol_version, is_enabled)
        VALUES ('fixture-server', 'fixture-profile', '2025-11-25', 1)"""
    ).lastrowid
    tool = db.execute(
        """INSERT INTO tools (server_id, name, public_name, status, created_at)
        VALUES (?, 'read', 'fixture.read', 'PENDING', ?)""",
        (server, now),
    ).lastrowid
    call = "00000000-0000-4000-8000-000000000001"
    db.execute(
        """INSERT INTO tool_calls
        (id, agent_id, rpc_id, tool_name, arguments_hash, decision, execution_status,
         response_status, created_at)
        VALUES (?, ?, '1', 'fixture.read', ?, 'PENDING', 'NOT_SENT', 'NOT_RECEIVED', ?)""",
        (call, agent, "b" * 64, now),
    )
    return {"user": user, "agent": agent, "server": server, "tool": tool, "call": call, "now": now}
