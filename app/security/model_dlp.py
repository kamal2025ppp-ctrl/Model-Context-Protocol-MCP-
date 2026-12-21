"""Server-side account matching and redacted security evidence for model requests."""

from datetime import datetime
from math import ceil

from ai_agent.dlp import MAX_USERS, DLPError
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json


def registered_usernames(db):
    # Do not select password hashes, tokens, display names or other account fields.
    rows = db.execute("SELECT username FROM users LIMIT ?", (MAX_USERS + 1,)).fetchall()
    if len(rows) > MAX_USERS:
        raise DLPError("DLP_SCAN_LIMIT")
    return tuple(row["username"] for row in rows)


WINDOW = 60
THRESHOLD = 3
COOLDOWN = 120


def retry_after(db, owner):
    row = db.execute(
        """SELECT created_at FROM audit_logs INDEXED BY ix_audit_logs_created_at
        WHERE created_at>? AND user_id=? AND event_code='MODEL_COOLDOWN'
        ORDER BY created_at DESC LIMIT 1""",
        (timestamp(-COOLDOWN), owner),
    ).fetchone()
    if row is None:
        return 0
    elapsed = datetime.fromisoformat(timestamp()) - datetime.fromisoformat(row[0])
    return max(0, min(COOLDOWN, ceil(COOLDOWN - elapsed.total_seconds())))


def _record(db, agent, event, reason, now):
    details = canonical_json({"reason": reason})
    db.execute(
        """INSERT INTO security_events
        (event_type,severity,details_json,review_status,created_at)
        VALUES (?,'HIGH',?,'OPEN',?)""",
        (event, details, now),
    )
    db.execute(
        """INSERT INTO audit_logs
        (user_id,agent_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,?,'DENY',?,?)""",
        (agent["owner_id"], agent["id"], event, f"agent:{agent['id']}", details, now),
    )


def record_block(db, agent, error, *, user_input=False):
    """Called under BEGIN IMMEDIATE so concurrent denials open only one incident."""
    now = timestamp()
    if error.output:
        _record(db, agent, "MODEL_RESPONSE_BLOCKED", error.reason, now)
        return 0
    if not user_input or error.reason == "DLP_SCAN_LIMIT":
        _record(db, agent, "MODEL_CONTEXT_BLOCKED", error.reason, now)
        return 0
    owner = agent["owner_id"]
    delay = retry_after(db, owner)
    if delay:
        return delay
    _record(db, agent, "MODEL_DATA_BLOCKED", error.reason, now)
    recent = db.execute(
        """SELECT 1 FROM audit_logs INDEXED BY ix_audit_logs_created_at
        WHERE created_at>? AND user_id=? AND event_code='MODEL_DATA_BLOCKED'
        ORDER BY created_at DESC LIMIT ?""",
        (timestamp(-WINDOW), owner, THRESHOLD),
    ).fetchall()
    if len(recent) < THRESHOLD:
        return 0
    _record(db, agent, "MODEL_COOLDOWN", "REPEATED_MODEL_INPUT_BLOCKS", now)
    return COOLDOWN
