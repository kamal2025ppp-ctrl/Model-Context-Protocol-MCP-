"""Single-use approvals tied to an immutable original call record."""

import json
from uuid import uuid4

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json

MAX_PENDING_PER_AGENT = 16
OPEN = ("PENDING", "APPROVED")
SELECT = """SELECT a.*,c.agent_id,c.tool_name,c.definition_id,c.policy_id,c.arguments_hash,
c.arguments_safe_json,c.action,c.resource_key,c.reason_code,c.decision,c.execution_status,
g.name AS agent_name,g.owner_id
FROM approval_requests a JOIN tool_calls c ON c.id=a.call_id
JOIN agents g ON g.id=c.agent_id"""


def _audit(db, approval_id, call_id, event, *, actor=None, agent=None):
    db.execute(
        """INSERT INTO audit_logs
        (user_id,agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,?,?,'SUCCESS','{}',?)""",
        (actor, agent, call_id, event, f"approval:{approval_id}", timestamp()),
    )


def expire(db):
    return db.execute(
        """UPDATE approval_requests SET status='EXPIRED'
        WHERE status IN ('PENDING','APPROVED') AND expires_at<=?""",
        (timestamp(),),
    ).rowcount


def invalidate_agent(db, agent_id):
    db.execute(
        """UPDATE approval_requests SET status='INVALIDATED'
        WHERE status IN ('PENDING','APPROVED') AND call_id IN
        (SELECT id FROM tool_calls WHERE agent_id=?)""",
        (agent_id,),
    )


def invalidate_server(db, server_id):
    db.execute(
        """UPDATE approval_requests SET status='INVALIDATED'
        WHERE status IN ('PENDING','APPROVED') AND call_id IN
        (SELECT c.id FROM tool_calls c JOIN tool_definitions d ON d.id=c.definition_id
        JOIN tools t ON t.id=d.tool_id WHERE t.server_id=?)""",
        (server_id,),
    )


def _view(row):
    item = dict(row)
    item.pop("dashboard_session_id", None)
    if item["status"] in OPEN and item["expires_at"] <= timestamp():
        item["status"] = "EXPIRED"
    raw = item.pop("arguments_safe_json")
    item["arguments_safe"] = json.loads(raw) if raw else None
    return item


def detail(db, approval_id):
    row = db.execute(SELECT + " WHERE a.id=?", (approval_id,)).fetchone()
    if row is None:
        raise AuthError(404, "APPROVAL_NOT_FOUND")
    return _view(row)


def requester_statuses(db, agent_id, dashboard_session, approval_ids):
    """Expose only effective status of requests bound to this dashboard session."""
    placeholders = ",".join("?" for _ in approval_ids)
    rows = db.execute(
        """SELECT a.id,a.status,a.expires_at FROM approval_requests a
        JOIN tool_calls c ON c.id=a.call_id
        WHERE c.agent_id=? AND a.dashboard_session_id=? AND a.id IN ("""
        + placeholders
        + ")",
        (agent_id, dashboard_session, *approval_ids),
    )
    now = timestamp()
    return {
        row["id"]: (
            "EXPIRED" if row["status"] in OPEN and row["expires_at"] <= now else row["status"]
        )
        for row in rows
    }


def list_requests(db, offset, limit, status=None, agent_id=None):
    # The read path exposes effective expiry without mutating historical rows.
    effective = (
        "CASE WHEN a.status IN ('PENDING','APPROVED') AND a.expires_at<=? "
        "THEN 'EXPIRED' ELSE a.status END"
    )
    conditions = []
    args = []
    if status:
        conditions.append(f"({effective})=?")
        args.extend([timestamp(), status])
    if agent_id is not None:
        conditions.append("c.agent_id=?")
        args.append(agent_id)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    total = db.execute("SELECT count(*) FROM (" + SELECT + where + ")", args).fetchone()[0]
    rows = db.execute(
        SELECT + where + " ORDER BY a.created_at DESC,a.id DESC LIMIT ? OFFSET ?",
        (*args, limit, offset),
    )
    return {
        "items": [_view(row) for row in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def my_decisions(db, actor, offset, limit):
    """Return only the authenticated reviewer's recorded decisions, not the audit log."""
    source = """ FROM audit_logs l
    LEFT JOIN approval_requests a ON l.object_ref = 'approval:' || a.id
    LEFT JOIN tool_calls c ON c.id = l.call_id
    LEFT JOIN agents g ON g.id = c.agent_id
    WHERE l.user_id=? AND l.outcome='SUCCESS'
    AND l.event_code IN ('APPROVAL_APPROVED','APPROVAL_REJECTED','APPROVAL_INVALIDATED')"""
    total = db.execute("SELECT count(*)" + source, (actor,)).fetchone()[0]
    rows = db.execute(
        """SELECT l.id, a.id AS approval_id, c.tool_name, g.name AS agent_name,
        CASE l.event_code WHEN 'APPROVAL_APPROVED' THEN 'APPROVED'
        WHEN 'APPROVAL_REJECTED' THEN 'REJECTED'
        ELSE 'INVALIDATED' END AS status, l.created_at AS reviewed_at"""
        + source
        + " ORDER BY l.created_at DESC,l.id DESC LIMIT ? OFFSET ?",
        (actor, limit, offset),
    )
    return {"items": [dict(row) for row in rows], "total": total, "offset": offset, "limit": limit}


def stats(db):
    now = timestamp()
    counts = dict.fromkeys(
        ("PENDING", "APPROVED", "REJECTED", "EXPIRED", "CONSUMED", "INVALIDATED"), 0
    )
    rows = db.execute(
        """SELECT CASE WHEN status IN ('PENDING','APPROVED') AND expires_at<=?
        THEN 'EXPIRED' ELSE status END AS effective,count(*) FROM approval_requests
        GROUP BY effective""",
        (now,),
    )
    counts.update(dict(rows))
    return counts


def create(db, call_id, agent_id, *, dashboard_session=None):
    expire(db)
    row = db.execute(
        "SELECT value_json FROM system_settings WHERE key='approval_ttl_seconds'"
    ).fetchone()
    ttl = json.loads(row[0]) if row else None
    if type(ttl) is not int or not 1 <= ttl <= 300:
        raise AuthError(503, "APPROVAL_CONFIGURATION_INVALID")
    count = db.execute(
        """SELECT count(*) FROM approval_requests a JOIN tool_calls c ON c.id=a.call_id
        WHERE c.agent_id=? AND a.status IN ('PENDING','APPROVED')""",
        (agent_id,),
    ).fetchone()[0]
    if count >= MAX_PENDING_PER_AGENT:
        raise AuthError(429, "APPROVAL_LIMIT")
    approval_id = str(uuid4())
    db.execute(
        """INSERT INTO approval_requests (id,call_id,status,created_at,expires_at,dashboard_session_id)
        VALUES (?,?,'PENDING',?,?,?)""",
        (approval_id, call_id, timestamp(), timestamp(ttl), dashboard_session),
    )
    actor = None
    if dashboard_session is not None:
        actor = db.execute(
            "SELECT user_id FROM admin_sessions WHERE id=?", (dashboard_session,)
        ).fetchone()[0]
    _audit(db, approval_id, call_id, "APPROVAL_REQUESTED", actor=actor, agent=agent_id)
    return detail(db, approval_id)


def _binding(db, approval_id):
    return db.execute(
        "SELECT dashboard_session_id FROM approval_requests WHERE id=?", (approval_id,)
    ).fetchone()[0]


def _current(db, item):
    session_id = _binding(db, item["id"])
    # A reviewed approval cannot revive a disabled identity, retired policy or tool.
    row = db.execute(
        """SELECT 1 FROM agents a JOIN users u ON u.id=a.owner_id
        JOIN tool_definitions d ON d.id=?
        JOIN tools t ON t.id=d.tool_id JOIN mcp_servers s ON s.id=t.server_id
        JOIN security_policies p ON p.id=?
        WHERE a.id=? AND a.is_active=1 AND u.is_active=1
        AND ((? IS NULL AND a.expires_at>?) OR EXISTS (
            SELECT 1 FROM admin_sessions b JOIN roles r ON r.id=u.role_id
            JOIN role_permissions rp ON rp.role_id=r.id
            JOIN permissions grant_code ON grant_code.id=rp.permission_id
            WHERE b.id=? AND b.user_id=a.owner_id AND b.revoked_at IS NULL
            AND b.expires_at>? AND r.code='SYSTEM_ADMIN' AND grant_code.code='agents.manage'
        ))
        AND t.public_name=? AND t.status='ACTIVE' AND s.is_enabled=1
        AND d.review_status='APPROVED' AND p.status='ACTIVE'""",
        (
            item["definition_id"],
            item["policy_id"],
            item["agent_id"],
            session_id,
            timestamp(),
            session_id,
            timestamp(),
            item["tool_name"],
        ),
    ).fetchone()
    return row is not None


def review(db, actor, approval_id, note, target):
    if target not in ("APPROVED", "REJECTED", "INVALIDATED"):
        raise AuthError(422, "APPROVAL_STATUS_INVALID")
    item = detail(db, approval_id)
    note = note.strip()
    if not note:
        raise AuthError(422, "REVIEW_NOTE_REQUIRED")
    allowed = ("APPROVED",) if target == "INVALIDATED" else ("PENDING",)
    if item["status"] not in allowed:
        raise AuthError(409, "APPROVAL_NOT_REVIEWABLE")
    if target == "APPROVED" and actor == item["owner_id"]:
        raise AuthError(403, "SELF_APPROVAL_FORBIDDEN")
    if target == "APPROVED" and (
        item["decision"] != "REQUIRE_APPROVAL"
        or item["execution_status"] != "NOT_SENT"
        or not _current(db, item)
    ):
        raise AuthError(409, "APPROVAL_CONTEXT_CHANGED")
    updated = db.execute(
        """UPDATE approval_requests SET status=?,reviewer_id=?,review_note=?,reviewed_at=?
        WHERE id=? AND status=? AND expires_at>?""",
        (target, actor, note, timestamp(), approval_id, item["status"], timestamp()),
    ).rowcount
    if updated != 1:
        raise AuthError(409, "APPROVAL_NOT_REVIEWABLE")
    _audit(db, approval_id, item["call_id"], "APPROVAL_" + target, actor=actor)
    return detail(db, approval_id)


def consume(db, approval_id, context, *, dashboard_session=None):
    """Only call from a transaction after a fresh REQUIRE_APPROVAL policy decision."""
    try:
        item = detail(db, approval_id)
    except AuthError as error:
        raise AuthError(403, "APPROVAL_INVALID") from error
    if item["status"] != "APPROVED":
        raise AuthError(403, "APPROVAL_" + item["status"])
    required = {
        "agent_id",
        "tool_name",
        "definition_id",
        "policy_id",
        "arguments_hash",
        "resource_key",
        "action",
    }
    if (
        _binding(db, approval_id) != dashboard_session
        or set(context) != required
        or item["decision"] != "REQUIRE_APPROVAL"
        or item["execution_status"] != "NOT_SENT"
        or not _current(db, item)
        or any(item[key] != value for key, value in context.items())
    ):
        raise AuthError(403, "APPROVAL_CONTEXT_CHANGED")
    changed = db.execute(
        """UPDATE approval_requests SET status='CONSUMED',consumed_at=?
        WHERE id=? AND status='APPROVED' AND expires_at>?""",
        (timestamp(), approval_id, timestamp()),
    ).rowcount
    if changed != 1:
        raise AuthError(403, "APPROVAL_INVALID")
    _audit(db, approval_id, item["call_id"], "APPROVAL_CONSUMED", agent=item["agent_id"])


def safe_summary(arguments, resource):
    # The resource is the approved identifier, not the full argument payload.
    return canonical_json(
        {"resource": resource, "argument_count": len(arguments), "redacted": True}
    )
