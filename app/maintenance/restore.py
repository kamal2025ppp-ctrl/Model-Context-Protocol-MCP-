"""Restore to a new offline database and invalidate restored authorization state."""

from app.approvals.store import invalidate_agent
from app.authentication.tokens import new_token, timestamp, token_hash
from app.database.backup import restore_to_new_database
from app.database.integrity import check_integrity
from app.database.manager import Database
from app.gateway.execution import recover_interrupted


def restore_safe(source, destination):
    path = restore_to_new_database(source, destination)
    database = Database(path)
    try:
        with database.session(write=True) as db:
            now = timestamp()
            db.execute("UPDATE admin_sessions SET revoked_at=? WHERE revoked_at IS NULL", (now,))
            agent_ids = db.execute("SELECT id FROM agents").fetchall()
            for row in agent_ids:
                invalidate_agent(db, row[0])
                db.execute(
                    "UPDATE agents SET token_hash=?,expires_at=? WHERE id=?",
                    (token_hash(new_token()), now, row[0]),
                )
            db.execute(
                "UPDATE approval_requests SET status='INVALIDATED' "
                "WHERE status IN ('PENDING','APPROVED')"
            )
            db.execute("UPDATE security_policies SET status='RETIRED' WHERE status='ACTIVE'")
            db.execute(
                """INSERT INTO audit_logs(event_code,outcome,details_json,created_at)
                VALUES ('RESTORE_STAGED','SUCCESS','{}',?)""",
                (now,),
            )
            check_integrity(db)
        recover_interrupted(database)
        return path
    except BaseException:
        # Only the new copy, never the original, is removed on failure.
        path.unlink(missing_ok=True)
        raise
