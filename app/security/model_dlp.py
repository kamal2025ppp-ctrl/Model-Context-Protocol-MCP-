"""Server-side account matching and redacted security evidence for model requests."""

from ai_agent.dlp import MAX_USERS, DLPError
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json


def registered_usernames(db):
    # Do not select password hashes, tokens, display names or other account fields.
    rows = db.execute("SELECT username FROM users LIMIT ?", (MAX_USERS + 1,)).fetchall()
    if len(rows) > MAX_USERS:
        raise DLPError("DLP_SCAN_LIMIT")
    return tuple(row["username"] for row in rows)


def record_block(db, agent, error):
    """Only the category and authorized operational IDs are persisted."""
    event = "MODEL_RESPONSE_BLOCKED" if error.output else "MODEL_DATA_BLOCKED"
    details = canonical_json({"reason": error.reason})
    now = timestamp()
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
