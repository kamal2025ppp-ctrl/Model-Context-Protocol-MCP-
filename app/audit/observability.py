"""Security events, redacted read models and bounded query helpers."""

import json
import re
from datetime import UTC, datetime

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.database.seed import DEFAULT_SETTINGS
from app.discovery.definitions import canonical_json
from app.maintenance.vault import NAME as BACKUP_NAME

# Only fixed operational codes and non-secret IDs/counts are exported.
REASONS = set(
    """
TOOL_NOT_AVAILABLE DEFINITION_CHANGED DEFINITION_INVALID DEFINITION_TOO_DEEP
DEFINITION_TOO_LARGE TOOL_NAME_INVALID SCHEMA_INVALID SCHEMA_DIALECT_UNSUPPORTED
SCHEMA_REFERENCE_UNSUPPORTED SCHEMA_REFERENCE_INVALID SCHEMA_COMPLEXITY_UNSUPPORTED
INVALID_SCHEMA RESOURCE_BINDING_INVALID RESOURCE_INVALID SERVER_NOT_CONNECTED
SERVER_DISABLED PROFILE_UNAVAILABLE SERVER_CHANGED DUPLICATE_TOOL_NAME
CATALOG_LIMIT_EXCEEDED CATALOG_CURSOR_INVALID CATALOG_PAGE_LIMIT
PUBLIC_NAME_COLLISION DISCOVERY_FAILED DISCOVERY_TIMEOUT DISCOVERY_CANCELLED
DISCOVERY_PROTOCOL_ERROR POLICY_UNAVAILABLE POLICY_CHANGED POLICY_ALLOW POLICY_DENY
DIRECT_REVIEW RISK_REVIEW APPROVAL_REQUIRED APPROVAL_CONSUMED APPROVAL_INVALID APPROVAL_PENDING APPROVAL_REJECTED
APPROVAL_EXPIRED APPROVAL_INVALIDATED APPROVAL_CONTEXT_CHANGED APPROVAL_NOT_REQUIRED
APPROVAL_CONFIGURATION_INVALID APPROVAL_LIMIT EXECUTION_CONFIGURATION_INVALID
OUTPUT_SCHEMA_UNSUPPORTED RESPONSE_DEPTH_EXCEEDED RESPONSE_SENSITIVE_DATA
RESPONSE_TOO_LARGE RESPONSE_SUSPICIOUS_CONTENT RESPONSE_CONTENT_INVALID
RESPONSE_CONTENT_UNSUPPORTED RESPONSE_SCHEMA_INVALID RESPONSE_INVALID RESPONSE_RELEASED
EXECUTION_UNKNOWN EXECUTION_CANCELLED EXECUTION_TIMEOUT INTERRUPTED_EXECUTION
TOOL_EXECUTION_FAILED SESSION_INVALID SESSION_REQUIRED AGENT_CREDENTIAL_INVALID
PERMISSION_DENIED ORIGIN_INVALID CSRF_INVALID
DLP_KNOWN_SECRET DLP_REGISTERED_USERNAME DLP_CREDENTIAL_FIELD DLP_CREDENTIAL_PATTERN
DLP_PERSONAL_DATA DLP_SCAN_LIMIT
UNTRUSTED_INSTRUCTION MODEL_CONTROL_FIELD MODEL_INTENT_MISMATCH REPEATED_MODEL_INPUT_BLOCKS
AUDIT_SCHEMA_CHANGED AUDIT_CHAIN_CHANGED AUDIT_ROW_CHANGED
""".split()
)
ENUM_VALUES = set(
    """
SYSTEM_ADMIN SECURITY_ADMIN APPROVER AUDITOR OPERATOR ACTIVE PENDING SUSPENDED DISABLED
ALLOW DENY REQUIRE_APPROVAL NOT_SENT DISPATCHED SUCCEEDED FAILED UNKNOWN
NOT_RECEIVED RELEASED BLOCKED ERROR OPEN ACKNOWLEDGED CLOSED INVALIDATED
CONFIRMED FALSE_POSITIVE MITIGATED OTHER
""".split()
)
COUNTS = {
    "version",
    "threshold",
    "hold_minutes",
    "window_seconds",
    "review_score",
    "risk_score",
    "risk_version",
    "new",
    "changed",
    "unchanged",
    "missing",
    "revoked",
    "server_id",
    "tool_id",
    "removed",
    "calls",
    "events",
    "sessions",
    "audit",
    "expired_approvals",
}
INDICATORS = {
    "INSTRUCTION_OVERRIDE",
    "INVISIBLE_FORMAT_CHARACTER",
    "PRIVILEGED_CONTEXT_REFERENCE",
    "STORED_DEFINITION_INVALID",
}
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
OBJECT = re.compile(r"(?:user|admin_session|agent|server|tool|definition|policy|event):[0-9]{1,19}")


def safe_details(raw):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    if not isinstance(value, dict):
        return {}
    output = {}
    for key, item in value.items():
        if key in COUNTS and type(item) is int and 0 <= item <= 2**63 - 1:
            output[key] = item
        elif key == "is_active" and type(item) is bool:
            output[key] = item
        elif key == "reason" and isinstance(item, str) and item in REASONS:
            output[key] = item
        elif key in {"role", "old_role", "new_role", "status", "response", "review_reason"}:
            if isinstance(item, str) and item in ENUM_VALUES:
                output[key] = item
        elif key == "approval_id" and isinstance(item, str) and UUID.fullmatch(item):
            output[key] = item
        elif key == "settings" and isinstance(item, list):
            output[key] = sorted({x for x in item if isinstance(x, str) and x in DEFAULT_SETTINGS})
        elif key == "backup_id" and isinstance(item, str) and BACKUP_NAME.fullmatch(item):
            output[key] = item
        elif key == "codes" and isinstance(item, list):
            output[key] = sorted({x for x in item if isinstance(x, str) and x in INDICATORS})
        elif key == "fields" and isinstance(item, list):
            allowed = {"username", "display_name", "role"}
            output[key] = sorted({x for x in item if isinstance(x, str) and x in allowed})
    return output


def _object_ref(value):
    if isinstance(value, str):
        if OBJECT.fullmatch(value):
            return value
        prefix, _, identifier = value.partition(":")
        if prefix in {"call", "approval"} and UUID.fullmatch(identifier):
            return value
    return None


def log_view(row):
    item = dict(row)
    item["details"] = safe_details(item.pop("details_json"))
    if "object_ref" in item:
        item["object_ref"] = _object_ref(item["object_ref"])
    return item


CALL_FIELDS = """c.id,c.agent_id,c.definition_id,c.policy_id,
CASE WHEN d.id IS NOT NULL THEN t.public_name ELSE NULL END AS tool_name,
c.action,c.decision,c.reason_code,c.execution_status,c.response_status,
c.created_at,c.dispatched_at,c.finished_at,c.processing_ms"""
CALL_FROM = """ FROM tool_calls c LEFT JOIN tool_definitions d ON c.definition_id=d.id
LEFT JOIN tools t ON d.tool_id=t.id"""
EVENT_FIELDS = """id,call_id,definition_id,event_type,severity,details_json,
review_status,reviewer_id,reviewed_at,created_at"""
AUDIT_FIELDS = """id,user_id,agent_id,call_id,event_code,object_ref,outcome,
details_json,created_at"""


def call_view(row):
    item = dict(row)
    if item["reason_code"] not in REASONS:
        item["reason_code"] = None
    return item


def utc(value):
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("Offset required")
        return dt.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError) as error:
        raise AuthError(422, "TIME_FILTER_INVALID") from error


def filters(exact, start=None, end=None, time_column="created_at"):
    conditions = []
    values = []
    for column, value in exact.items():
        if value is not None:
            conditions.append(column + "=?")
            values.append(value)
    start, end = utc(start), utc(end)
    if start is not None and end is not None and start >= end:
        raise AuthError(422, "TIME_RANGE_INVALID")
    if start is not None:
        conditions.append(time_column + ">=?")
        values.append(start)
    if end is not None:
        conditions.append(time_column + "<?")
        values.append(end)
    return (" WHERE " + " AND ".join(conditions) if conditions else ""), values


def page(db, fields, source, exact, start, end, offset, limit, order, view, time_column):
    where, values = filters(exact, start, end, time_column)
    total = db.execute("SELECT count(*)" + source + where, values).fetchone()[0]
    sql = "SELECT " + fields + source + where + " ORDER BY " + order + " LIMIT ? OFFSET ?"
    rows = db.execute(sql, (*values, limit, offset))
    return {"items": [view(row) for row in rows], "total": total, "offset": offset, "limit": limit}


def calls(db, offset, limit, start=None, end=None, **exact):
    fields = {"c." + key: value for key, value in exact.items() if key != "tool_name"}
    if exact.get("tool_name") is not None:
        fields["t.public_name"] = exact["tool_name"]
    return page(
        db,
        CALL_FIELDS,
        CALL_FROM,
        fields,
        start,
        end,
        offset,
        limit,
        "c.created_at DESC,c.id DESC",
        call_view,
        "c.created_at",
    )


def events(db, offset, limit, start=None, end=None, **exact):
    return page(
        db,
        EVENT_FIELDS,
        " FROM security_events",
        exact,
        start,
        end,
        offset,
        limit,
        "created_at DESC,id DESC",
        log_view,
        "created_at",
    )


def audit(db, offset, limit, start=None, end=None, **exact):
    return page(
        db,
        AUDIT_FIELDS,
        " FROM audit_logs",
        exact,
        start,
        end,
        offset,
        limit,
        "created_at DESC,id DESC",
        log_view,
        "created_at",
    )


def call_detail(db, call_id):
    row = db.execute("SELECT " + CALL_FIELDS + CALL_FROM + " WHERE c.id=?", (call_id,)).fetchone()
    if row is None:
        raise AuthError(404, "CALL_NOT_FOUND")
    return call_view(row)


def event_detail(db, event_id):
    row = db.execute(
        "SELECT " + EVENT_FIELDS + " FROM security_events WHERE id=?", (event_id,)
    ).fetchone()
    if row is None:
        raise AuthError(404, "EVENT_NOT_FOUND")
    return log_view(row)


def audit_detail(db, log_id):
    row = db.execute("SELECT " + AUDIT_FIELDS + " FROM audit_logs WHERE id=?", (log_id,)).fetchone()
    if row is None:
        raise AuthError(404, "AUDIT_NOT_FOUND")
    return log_view(row)


def review_event(db, actor, event_id, target, reason):
    item = event_detail(db, event_id)
    expected = {"ACKNOWLEDGED": "OPEN", "CLOSED": "ACKNOWLEDGED"}.get(target)
    if item["review_status"] != expected or expected is None:
        raise AuthError(409, "EVENT_STATE_INVALID")
    changed = db.execute(
        """UPDATE security_events SET review_status=?,reviewer_id=?,reviewed_at=?
        WHERE id=? AND review_status=?""",
        (target, actor, timestamp(), event_id, expected),
    ).rowcount
    if changed != 1:
        raise AuthError(409, "EVENT_STATE_INVALID")
    db.execute(
        """INSERT INTO audit_logs
        (user_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,?, 'SUCCESS',?,?)""",
        (
            actor,
            item["call_id"],
            "EVENT_" + target,
            f"event:{event_id}",
            canonical_json({"status": target, "review_reason": reason}),
            timestamp(),
        ),
    )
    return event_detail(db, event_id)


def grouped(db, source, column, states, start, end):
    where, args = filters({}, start, end)
    rows = db.execute(
        "SELECT " + column + ",count(*)" + source + where + " GROUP BY " + column, args
    )
    result = dict.fromkeys(states, 0)
    result.update({row[0]: row[1] for row in rows if row[0] in result})
    return result


def record_denial(db, call_id, reason):
    """Categorize a finalized denial, atomically with its call and audit row."""
    if reason in {"POLICY_UNAVAILABLE", "POLICY_CHANGED", "DEFINITION_CHANGED", "DISCOVERY_FAILED"}:
        event_type, severity = "SECURITY_CONTROL_FAILURE", "HIGH"
    elif reason.startswith("APPROVAL_"):
        event_type, severity = "APPROVAL_DENIED", "MEDIUM"
    elif reason in {"INVALID_SCHEMA", "RESOURCE_INVALID", "RESOURCE_BINDING_INVALID"}:
        event_type, severity = "INVALID_ARGUMENTS", "MEDIUM"
    elif reason in {"POLICY_DENY", "TOOL_NOT_AVAILABLE"}:
        event_type, severity = "UNAUTHORIZED_TOOL_CALL", "MEDIUM"
    else:
        event_type, severity = "CALL_DENIED", "LOW"
    db.execute(
        """INSERT INTO security_events
        (call_id,definition_id,event_type,severity,details_json,review_status,created_at)
        SELECT id,definition_id,?,?,?,'OPEN',? FROM tool_calls WHERE id=? AND decision='DENY'""",
        (event_type, severity, canonical_json({"reason": reason}), timestamp(), call_id),
    )
