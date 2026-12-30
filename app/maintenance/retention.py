"""Bounded explicit retention batches; never purge unresolved security evidence."""

from app.approvals.store import expire
from app.audit.integrity import allow_audit_mutation
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json
from app.maintenance.settings import read_value

BATCH = 100


def cutoffs(db):
    return (
        timestamp(-86400 * read_value(db, "retention_days")),
        timestamp(-86400 * read_value(db, "expired_session_retention_days")),
    )


def candidates(db):
    cutoff, sessions = cutoffs(db)
    # Purge only complete old call bundles without open/recent dependent records.
    calls = [
        row[0]
        for row in db.execute(
            """SELECT c.id FROM tool_calls c WHERE c.created_at<?
            AND NOT EXISTS (SELECT 1 FROM agent_holds h WHERE h.call_id=c.id
                AND h.released_at IS NULL AND (h.until_at IS NULL OR h.until_at>
                strftime('%Y-%m-%dT%H:%M:%fZ','now')))
            AND NOT EXISTS (SELECT 1 FROM evidence x JOIN investigations i ON i.id=x.case_id
                WHERE x.call_id=c.id AND i.closed IS NULL)
            AND c.execution_status<>'DISPATCHED' AND c.decision<>'PENDING'
            AND (c.finished_at IS NULL OR c.finished_at<?)
            AND NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.call_id=c.id
                AND (a.status IN ('PENDING','APPROVED') OR a.created_at>=?
                OR a.expires_at>=? OR a.reviewed_at>=? OR a.consumed_at>=?))
            AND NOT EXISTS (SELECT 1 FROM security_events e WHERE e.call_id=c.id
                AND (e.review_status<>'CLOSED' OR e.created_at>=? OR e.reviewed_at>=?
                OR e.id=(SELECT max(id) FROM security_events)))
            AND NOT EXISTS (SELECT 1 FROM audit_logs l WHERE l.call_id=c.id
                AND (l.created_at>=? OR l.id=(SELECT max(id) FROM audit_logs)))
            ORDER BY c.created_at,c.id LIMIT ?""",
            (cutoff,) * 9 + (BATCH,),
        )
    ]
    # Keep the highest numeric ID to avoid SQLite rowid reuse in audit references.
    old_sessions = [
        row[0]
        for row in db.execute(
            """SELECT id FROM admin_sessions WHERE expires_at<? AND id<
            (SELECT max(id) FROM admin_sessions)
            AND NOT EXISTS (SELECT 1 FROM approval_requests a
                WHERE a.dashboard_session_id=admin_sessions.id)
            ORDER BY id LIMIT ?""",
            (sessions, BATCH),
        )
    ]
    standalone_events = [
        row[0]
        for row in db.execute(
            """SELECT id FROM security_events WHERE call_id IS NULL AND review_status='CLOSED'
            AND NOT EXISTS (SELECT 1 FROM evidence x JOIN investigations i ON i.id=x.case_id
                WHERE x.event_id=security_events.id AND i.closed IS NULL)
            AND created_at<? AND reviewed_at<? AND id<(SELECT max(id) FROM security_events)
            AND NOT EXISTS (SELECT 1 FROM audit_logs l WHERE
                l.object_ref='event:'||security_events.id AND l.created_at>=?)
            ORDER BY id LIMIT ?""",
            (cutoff, cutoff, cutoff, BATCH),
        )
    ]
    standalone_logs = [
        row[0]
        for row in db.execute(
            """SELECT id FROM audit_logs WHERE call_id IS NULL AND created_at<?
            AND coalesce(object_ref,'') NOT LIKE 'case:%'
            AND id<(SELECT max(id) FROM audit_logs)
            AND NOT EXISTS (SELECT 1 FROM security_events e WHERE
                audit_logs.object_ref='event:'||e.id AND e.review_status<>'CLOSED')
            ORDER BY id LIMIT ?""",
            (cutoff, BATCH),
        )
    ]
    return {
        "calls": calls,
        "sessions": old_sessions,
        "events": standalone_events,
        "audit": standalone_logs,
    }


def preview(db):
    return {key: len(items) for key, items in candidates(db).items()}


def run(db, actor):
    expired = expire(db)
    items = candidates(db)
    result = {"expired_approvals": expired}
    with allow_audit_mutation(db, "retention"):
        for key, table in (
            ("sessions", "admin_sessions"),
            ("events", "security_events"),
            ("audit", "audit_logs"),
        ):
            result[key] = sum(
                db.execute(f"DELETE FROM {table} WHERE id=?", (identifier,)).rowcount
                for identifier in items[key]
            )
        # Child records must be removed first, respecting existing RESTRICT constraints.
        for call_id in items["calls"]:
            for table in ("approval_requests", "security_events", "audit_logs"):
                db.execute(f"DELETE FROM {table} WHERE call_id=?", (call_id,))
            db.execute("DELETE FROM tool_calls WHERE id=?", (call_id,))
    result["calls"] = len(items["calls"])
    db.execute(
        """INSERT INTO audit_logs(user_id,event_code,outcome,details_json,created_at)
        VALUES (?,'RETENTION_RUN','SUCCESS',?,?)""",
        (actor, canonical_json(result), timestamp()),
    )
    return result
