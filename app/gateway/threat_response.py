"""Optional escalation and durable holds. No rule can grant an operation."""

import os

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json
from app.services.agents import invalidate

REASONS = {"POLICY_DENY", "TOOL_NOT_AVAILABLE"}


def enabled():
    return os.environ.get("MCP_SENTINEL_AUTO_CONTAIN") == "1"


def rules(db):
    row = db.execute(
        """SELECT version,threshold,window_seconds,hold_minutes,review_score
        FROM response_rules WHERE id=1"""
    ).fetchone()
    if row is None:
        raise AuthError(503, "RESPONSE_CONFIGURATION_UNAVAILABLE")
    return dict(row)


def needs_review(db, score, approval_id, agent_id):
    if score >= rules(db)["review_score"]:
        return True
    if not approval_id:
        return False
    # Risk can fall while a reviewer is working. Still consume and verify the
    # exact original approval, never treat a supplied ID as authorization.
    row = db.execute(
        """SELECT 1 FROM approval_requests p JOIN tool_calls c ON c.id=p.call_id
        WHERE p.id=? AND c.agent_id=? AND c.reason_code='RISK_REVIEW'""",
        (approval_id, agent_id),
    ).fetchone()
    return row is not None


def contain(db, agent_id, result):
    if not enabled() or result["decision"] != "DENY" or result["reason"] not in REASONS:
        return False
    config = rules(db)
    threshold = config["threshold"]
    now = timestamp()
    previous = db.execute("SELECT * FROM agent_holds WHERE agent_id=?", (agent_id,)).fetchone()
    start = timestamp(-config["window_seconds"])
    if previous:
        end = previous["released_at"] or previous["until_at"]
        if not end or end > now:
            return False
        start = max(start, end)
    count = db.execute(
        """SELECT count(*) FROM (
        SELECT 1 FROM tool_calls WHERE agent_id=? AND decision='DENY'
        AND reason_code IN ('POLICY_DENY','TOOL_NOT_AVAILABLE')
        AND created_at BETWEEN ? AND ? AND rowid>coalesce((
        SELECT c.rowid FROM agent_holds h JOIN tool_calls c ON c.id=h.call_id
        WHERE h.agent_id=?),0) LIMIT ?)""",
        (agent_id, start, now, agent_id, threshold),
    ).fetchone()[0]
    if count < threshold:
        return False
    duration = config["hold_minutes"]
    until = timestamp(duration * 60) if duration else None
    call = result["call_id"]
    reason = result["reason"]
    db.execute(
        """INSERT INTO agent_holds VALUES (?,?,?,?,NULL,?,?)
        ON CONFLICT(agent_id) DO UPDATE SET call_id=excluded.call_id,
        started_at=excluded.started_at,until_at=excluded.until_at,released_at=NULL,
        reason=excluded.reason,rule_version=excluded.rule_version""",
        (agent_id, call, now, until, reason, config["version"]),
    )
    invalidate(db, agent_id)
    details = canonical_json({"reason": reason, "calls": count, "until": until, **config})
    db.execute(
        """INSERT INTO audit_logs
        (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,'AUTO_AGENT_CONTAINED',?,'SUCCESS',?,?)""",
        (agent_id, call, f"agent:{agent_id}", details, now),
    )
    db.execute(
        """INSERT INTO security_events
        (call_id,event_type,severity,details_json,review_status,created_at)
        VALUES (?,'AUTO_AGENT_CONTAINED','HIGH',?,'OPEN',?)""",
        (call, details, now),
    )
    return True
