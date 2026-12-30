import sqlite3

import pytest

# Field names verified against section 3.9 of the approved report.
FIELDS = {
    "response_rules": "id version threshold window_seconds hold_minutes review_score",
    "agent_holds": "agent_id call_id started_at until_at released_at reason rule_version",
    "call_origins": "call_id channel actor",
    "investigations": "id investigator severity opened closed finding recommendation",
    "evidence": "id case_id call_id event_id captured snapshot digest",
    "notification_reads": "user_id role notice read_at",
    "risk_profiles": "version settings author created_at",
    "risk_scores": "call_id owner server version points score band",
    "roles": "id code name",
    "permissions": "id code description",
    "role_permissions": "role_id permission_id",
    "users": "id role_id username display_name password_hash is_active created_at",
    "agents": "id owner_id name token_hash expires_at is_active created_at",
    "admin_sessions": "id user_id token_hash csrf_hash expires_at revoked_at",
    "mcp_servers": "id name profile_key protocol_version is_enabled last_seen_at",
    "tools": "id server_id name public_name status created_at",
    "tool_definitions": (
        "id tool_id version_no definition_json definition_hash resource_binding_json "
        "review_status reviewer_id reviewed_at review_note discovered_at"
    ),
    "security_policies": (
        "id version_no rego_source policy_data_json policy_hash status author_id "
        "created_at activated_at"
    ),
    "tool_calls": (
        "id agent_id rpc_id tool_name definition_id policy_id arguments_hash arguments_safe_json "
        "resource_key action decision reason_code execution_status response_status created_at "
        "dispatched_at finished_at processing_ms"
    ),
    "approval_requests": (
        "id call_id status reviewer_id review_note created_at expires_at reviewed_at consumed_at "
        "dashboard_session_id"
    ),
    "security_events": (
        "id call_id definition_id event_type severity details_json review_status reviewer_id "
        "reviewed_at created_at"
    ),
    "audit_logs": (
        "id user_id agent_id call_id event_code object_ref outcome details_json created_at"
    ),
    "audit_chain": "seq audit_id operation row_hash previous_hash chain_hash",
    "system_settings": "key value_json updated_by updated_at",
}


def test_exact_tables(db):
    actual = {
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    assert actual == set(FIELDS) | {"schema_migrations"}


@pytest.mark.parametrize("table,fields", FIELDS.items())
def test_dictionary_fields(db, table, fields):
    actual = db.execute(f"PRAGMA table_info({table})").fetchall()
    assert [row["name"] for row in actual] == fields.split()
    assert all(row["type"] in {"INTEGER", "TEXT", "REAL"} for row in actual)
    if table == "tool_calls":
        assert actual[-1]["type"] == "REAL"


@pytest.mark.parametrize("table", FIELDS)
def test_every_foreign_key_is_indexed(db, table):
    indexed = set()
    for index in db.execute(f"PRAGMA index_list({table})").fetchall():
        # Index names originate from trusted schema, not external input.
        columns = db.execute(f"PRAGMA index_info({index['name']})").fetchall()
        if columns:
            indexed.add(columns[0]["name"])
    for fk in db.execute(f"PRAGMA foreign_key_list({table})"):
        assert fk["from"] in indexed, (table, fk["from"])
        cascade = table in {"risk_scores", "call_origins"} and fk["from"] == "call_id"
        assert fk["on_delete"] == ("CASCADE" if cascade else "RESTRICT")


def test_approved_definition_is_unique(db, records):
    sql = """INSERT INTO tool_definitions
        (tool_id, version_no, definition_json, definition_hash, review_status, discovered_at)
        VALUES (?, ?, '{}', ?, 'APPROVED', ?)"""
    db.execute(sql, (records["tool"], 1, "a" * 64, records["now"]))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, (records["tool"], 2, "b" * 64, records["now"]))
    db.execute("UPDATE tool_definitions SET review_status='SUPERSEDED'")
    db.execute(sql, (records["tool"], 2, "b" * 64, records["now"]))


def test_single_active_policy(db, records):
    sql = """INSERT INTO security_policies
        (version_no, rego_source, policy_data_json, policy_hash, status, author_id, created_at)
        VALUES (?, 'fixture', '{}', ?, 'ACTIVE', ?, ?)"""
    db.execute(sql, (1, "a" * 64, records["user"], records["now"]))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, (2, "b" * 64, records["user"], records["now"]))


def test_approval_call_unique(db, records):
    sql = """INSERT INTO approval_requests (id, call_id, status, created_at, expires_at)
        VALUES (?, ?, 'PENDING', ?, ?)"""
    db.execute(sql, ("approval-1", records["call"], records["now"], records["now"]))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(sql, ("approval-2", records["call"], records["now"], records["now"]))


@pytest.mark.parametrize(
    "assignment",
    [
        "decision = 'MAYBE'",
        "execution_status = 'DISPATCHED'",
        "response_status = 'UNDEFINED'",
        "arguments_hash = 'not-a-hash'",
        "arguments_safe_json = 'invalid-json'",
        "processing_ms = -1",
        "agent_id = -1",
    ],
)
def test_invalid_call_rejected(db, records, assignment):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"UPDATE tool_calls SET {assignment} WHERE id = ?", (records["call"],))


def test_reference_delete_rejected(db, records):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM users WHERE id = ?", (records["user"],))


def test_invalid_enum_and_flags(db, records):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE tools SET status='OTHER'")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE users SET is_active=2")
