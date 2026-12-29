"""Opt-in containment; never grants access or automatically reactivates agents."""

import os

from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json
from app.services.agents import invalidate

THRESHOLD = 5
WINDOW = 60
REASONS = {"POLICY_DENY", "TOOL_NOT_AVAILABLE"}


def contain(db, agent_id, result):
    if os.environ.get("MCP_SENTINEL_AUTO_CONTAIN") != "1":
        return False
    if result["decision"] != "DENY" or result["reason"] not in REASONS:
        return False
    count = db.execute(
        """SELECT count(*) FROM (
        SELECT 1 FROM tool_calls WHERE agent_id=? AND decision='DENY'
        AND reason_code IN ('POLICY_DENY','TOOL_NOT_AVAILABLE')
        AND created_at>=? LIMIT ?)""",
        (agent_id, timestamp(-WINDOW), THRESHOLD),
    ).fetchone()[0]
    if count < THRESHOLD:
        return False
    changed = db.execute(
        "UPDATE agents SET is_active=0 WHERE id=? AND is_active=1", (agent_id,)
    ).rowcount
    if not changed:
        return False
    invalidate(db, agent_id)
    now = timestamp()
    details = canonical_json({"reason": result["reason"], "calls": count})
    db.execute(
        """INSERT INTO audit_logs
        (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,'AUTO_AGENT_CONTAINED',?,'SUCCESS',?,?)""",
        (agent_id, result["call_id"], f"agent:{agent_id}", details, now),
    )
    db.execute(
        """INSERT INTO security_events
        (call_id,event_type,severity,details_json,review_status,created_at)
        VALUES (?,'AUTO_AGENT_CONTAINED','HIGH',?,'OPEN',?)""",
        (result["call_id"], details, now),
    )
    return True
