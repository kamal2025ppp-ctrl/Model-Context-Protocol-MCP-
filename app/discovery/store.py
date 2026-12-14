"""Atomic tool inventory and version review; metadata is always untrusted."""

import json

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery.definitions import (
    InspectedDefinition,
    canonical_json,
    fingerprint,
    inspect_definition,
)

TOOL_FIELDS = "id,server_id,name,public_name,status,created_at"


def _audit(db, actor, code, object_ref, outcome, details):
    db.execute(
        """INSERT INTO audit_logs
        (user_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,?,?,?)""",
        (actor, code, object_ref, outcome, canonical_json(details), timestamp()),
    )


def _event(db, code, severity, definition_id, details):
    db.execute(
        """INSERT INTO security_events
        (definition_id,event_type,severity,details_json,review_status,created_at)
        VALUES (?,?,?,?,'OPEN',?)""",
        (definition_id, code, severity, canonical_json(details), timestamp()),
    )


def get_tool(db, tool_id: int) -> dict:
    row = db.execute("SELECT " + TOOL_FIELDS + " FROM tools WHERE id=?", (tool_id,)).fetchone()
    if row is None:
        raise AuthError(404, "TOOL_NOT_FOUND")
    return dict(row)


def _latest(db, tool_id):
    return db.execute(
        "SELECT * FROM tool_definitions WHERE tool_id=? ORDER BY version_no DESC LIMIT 1",
        (tool_id,),
    ).fetchone()


def _definition_view(row) -> dict:
    result = dict(row)
    document = json.loads(result.pop("definition_json"))
    raw_binding = result.pop("resource_binding_json")
    result["definition"] = document
    result["resource_binding"] = json.loads(raw_binding) if raw_binding else None
    try:
        inspected = inspect_definition(document)
        result["integrity_valid"] = inspected.digest == result["definition_hash"]
        result["indicators"] = inspected.indicators
    except AuthError:
        result["integrity_valid"] = False
        result["indicators"] = ["STORED_DEFINITION_INVALID"]
    return result


def get_definition(db, definition_id: int) -> dict:
    row = db.execute("SELECT * FROM tool_definitions WHERE id=?", (definition_id,)).fetchone()
    if row is None:
        raise AuthError(404, "DEFINITION_NOT_FOUND")
    return _definition_view(row)


def _invalidate_reviews(db, tool_id):
    db.execute(
        """UPDATE approval_requests SET status='INVALIDATED'
        WHERE status IN ('PENDING','APPROVED') AND call_id IN (
        SELECT c.id FROM tool_calls c JOIN tool_definitions d ON c.definition_id=d.id
        WHERE d.tool_id=?)""",
        (tool_id,),
    )
    db.execute(
        """UPDATE tool_definitions SET review_status='SUPERSEDED'
        WHERE tool_id=? AND review_status IN ('PENDING','APPROVED')""",
        (tool_id,),
    )


def _suspend(db, tool_id):
    _invalidate_reviews(db, tool_id)
    db.execute(
        "UPDATE tools SET status='SUSPENDED' WHERE id=? AND status<>'DISABLED'",
        (tool_id,),
    )


def fail_discovery(db, actor, server_id, reason):
    rows = db.execute("SELECT id FROM tools WHERE server_id=?", (server_id,)).fetchall()
    for row in rows:
        _suspend(db, row[0])
    _event(db, "DISCOVERY_FAILED", "HIGH", None, {"server_id": server_id, "reason": reason})
    _audit(db, actor, "DISCOVERY", f"server:{server_id}", "FAILED", {"reason": reason})


def _public_name(server_id, item):
    candidate = f"s{server_id}.{item.name}"
    if len(candidate) <= 128:
        return candidate
    # Long names use a deterministic, server-scoped hash of the original name.
    return f"s{server_id}.sha256.{fingerprint(item.name)}"


def synchronize(db, actor, server_id, items: list[InspectedDefinition]) -> dict:
    existing = {
        row["name"]: row
        for row in db.execute("SELECT * FROM tools WHERE server_id=?", (server_id,))
    }
    counts = {"new": 0, "changed": 0, "unchanged": 0, "missing": 0}
    for item in items:
        tool = existing.pop(item.name, None)
        if tool is None:
            public_name = _public_name(server_id, item)
            # A collision is a failed discovery, not permission to overwrite another tool.
            if db.execute("SELECT 1 FROM tools WHERE public_name=?", (public_name,)).fetchone():
                raise AuthError(422, "PUBLIC_NAME_COLLISION")
            tool_id = db.execute(
                """INSERT INTO tools (server_id,name,public_name,status,created_at)
                VALUES (?,?,?,'PENDING',?)""",
                (server_id, item.name, public_name, timestamp()),
            ).lastrowid
            version = 1
            counts["new"] += 1
        else:
            tool_id = tool["id"]
            latest = _latest(db, tool_id)
            if (
                latest is not None
                and latest["definition_hash"] == item.digest
                and latest["definition_json"] == item.canonical
                and latest["review_status"] != "SUPERSEDED"
            ):
                counts["unchanged"] += 1
                continue
            _suspend(db, tool_id)
            version = latest["version_no"] + 1 if latest else 1
            counts["changed"] += 1
        definition_id = db.execute(
            """INSERT INTO tool_definitions
            (tool_id,version_no,definition_json,definition_hash,review_status,discovered_at)
            VALUES (?,?,?,?,'PENDING',?)""",
            (tool_id, version, item.canonical, item.digest, timestamp()),
        ).lastrowid
        if version > 1:
            _event(db, "DEFINITION_CHANGED", "HIGH", definition_id, {"tool_id": tool_id})
        if item.indicators:
            _event(db, "SUSPICIOUS_METADATA", "HIGH", definition_id, {"codes": item.indicators})
    for tool in existing.values():
        latest = _latest(db, tool["id"])
        if latest is not None and latest["review_status"] != "SUPERSEDED":
            _suspend(db, tool["id"])
            _event(db, "TOOL_MISSING", "HIGH", latest["id"], {"tool_id": tool["id"]})
        counts["missing"] += 1
    db.execute("UPDATE mcp_servers SET last_seen_at=? WHERE id=?", (timestamp(), server_id))
    _audit(db, actor, "DISCOVERY", f"server:{server_id}", "SUCCESS", counts)
    return counts


def list_tools(db, offset, limit, server_id=None, status=None, search=None):
    filters = []
    args = []
    if server_id is not None:
        filters.append("server_id=?")
        args.append(server_id)
    if status is not None:
        filters.append("status=?")
        args.append(status)
    if search:
        filters.append("instr(lower(public_name),lower(?))>0")
        args.append(search)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    total = db.execute("SELECT count(*) FROM tools" + where, args).fetchone()[0]
    sql = "SELECT " + TOOL_FIELDS + " FROM tools" + where + " ORDER BY id DESC LIMIT ? OFFSET ?"
    items = [dict(row) for row in db.execute(sql, (*args, limit, offset))]
    return {"items": items, "total": total, "offset": offset, "limit": limit}


def definitions(db, tool_id, offset, limit):
    get_tool(db, tool_id)
    total = db.execute(
        "SELECT count(*) FROM tool_definitions WHERE tool_id=?", (tool_id,)
    ).fetchone()[0]
    rows = db.execute(
        """SELECT * FROM tool_definitions WHERE tool_id=?
        ORDER BY version_no DESC LIMIT ? OFFSET ?""",
        (tool_id, limit, offset),
    )
    return {
        "items": [_definition_view(row) for row in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def integrity(db, tool_id):
    tool = get_tool(db, tool_id)
    latest = _latest(db, tool_id)
    if latest is None:
        return {"tool_id": tool_id, "status": tool["status"], "integrity_valid": False}
    view = _definition_view(latest)
    return {
        "tool_id": tool_id,
        "status": tool["status"],
        "definition_id": view["id"],
        "definition_hash": view["definition_hash"],
        "review_status": view["review_status"],
        "integrity_valid": view["integrity_valid"],
        "scope": "stored_definition_only",
    }


def compare(db, definition_id, other_id):
    left = get_definition(db, definition_id)
    right = get_definition(db, other_id)
    if left["tool_id"] != right["tool_id"]:
        raise AuthError(422, "DEFINITION_TOOL_MISMATCH")
    a, b = left["definition"], right["definition"]
    keys = sorted(key for key in a.keys() | b.keys() if a.get(key) != b.get(key))
    return {
        "from_id": other_id,
        "to_id": definition_id,
        "from_hash": right["definition_hash"],
        "to_hash": left["definition_hash"],
        "changed_fields": keys,
    }


def review(db, actor, definition_id, body, approve):
    row = get_definition(db, definition_id)
    tool = get_tool(db, row["tool_id"])
    latest = _latest(db, tool["id"])
    if (
        latest["id"] != definition_id
        or row["review_status"] != "PENDING"
        or row["definition_hash"] != body.expected_hash
        or not row["integrity_valid"]
        or tool["status"] == "DISABLED"
    ):
        raise AuthError(409, "DEFINITION_NOT_REVIEWABLE")
    note = body.note.strip()
    if not note:
        raise AuthError(422, "REVIEW_NOTE_REQUIRED")
    binding = None
    if approve:
        if row["indicators"] and not body.acknowledge_indicators:
            raise AuthError(409, "INDICATORS_REQUIRE_ACKNOWLEDGEMENT")
        schema = row["definition"]["inputSchema"]
        arg = body.binding.resource_argument
        prop = schema.get("properties", {}).get(arg)
        if (
            arg not in schema.get("required", [])
            or not isinstance(prop, dict)
            or prop.get("type") not in ("string", "integer")
        ):
            raise AuthError(422, "RESOURCE_BINDING_INVALID")
        binding = canonical_json(body.binding.model_dump())
    status = "APPROVED" if approve else "REJECTED"
    db.execute(
        """UPDATE tool_definitions SET review_status=?,resource_binding_json=?,
        reviewer_id=?,reviewed_at=?,review_note=? WHERE id=?""",
        (status, binding, actor, timestamp(), note, definition_id),
    )
    db.execute(
        "UPDATE tools SET status=? WHERE id=?",
        ("ACTIVE" if approve else "SUSPENDED", tool["id"]),
    )
    _audit(db, actor, f"DEFINITION_{status}", f"definition:{definition_id}", "SUCCESS", {})
    return get_definition(db, definition_id)


def set_status(db, actor, tool_id, status):
    get_tool(db, tool_id)
    _invalidate_reviews(db, tool_id)
    latest = _latest(db, tool_id)
    if latest is not None and latest["review_status"] == "REJECTED":
        db.execute(
            "UPDATE tool_definitions SET review_status='SUPERSEDED' WHERE id=?",
            (latest["id"],),
        )
    db.execute("UPDATE tools SET status=? WHERE id=?", (status, tool_id))
    _audit(db, actor, "TOOL_STATUS_CHANGED", f"tool:{tool_id}", "SUCCESS", {"status": status})
    return get_tool(db, tool_id)


def history(db, offset, limit):
    total = db.execute("SELECT count(*) FROM audit_logs WHERE event_code='DISCOVERY'").fetchone()[0]
    rows = db.execute(
        """SELECT id,user_id,object_ref,outcome,details_json,created_at FROM audit_logs
        WHERE event_code='DISCOVERY' ORDER BY id DESC LIMIT ? OFFSET ?""",
        (limit, offset),
    )
    items = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("details_json"))
        items.append(item)
    return {"items": items, "total": total, "offset": offset, "limit": limit}
