"""Bounded, redacted case snapshots. No tool or model invocation."""

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.audit.integrity import verify
from app.audit.observability import safe_details
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session, require_permission
from app.discovery.definitions import canonical_json, fingerprint

router = APIRouter(prefix="/investigations")
READ = ("SYSTEM_ADMIN", "SECURITY_ADMIN", "AUDITOR")
Identifier = Annotated[int, Field(gt=0, le=2**63 - 1)]


class Capture(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    call_id: str | None = Field(default=None, pattern="^[a-f0-9-]{36}$")
    event_id: Identifier | None = None
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"


class Resolution(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    finding: Literal["CONFIRMED", "FALSE_POSITIVE", "INCONCLUSIVE"]
    recommendation: Literal["REVIEW_POLICY", "REVIEW_AGENT", "MONITOR", "NO_ACTION"]
    last_evidence: Identifier


def authorize(db, actor, roles):
    if actor["role"] not in roles:
        raise AuthError(403, "PERMISSION_DENIED")
    for permission in ("audit.read", "calls.read", "events.read"):
        require_permission(db, actor, permission)


def case(db, number):
    row = db.execute("SELECT * FROM investigations WHERE id=?", (number,)).fetchone()
    if not row:
        raise AuthError(404, "CASE_NOT_FOUND")
    return dict(row)


def log(db, actor, number, action, details):
    db.execute(
        """INSERT INTO audit_logs(user_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,'SUCCESS',?,?)""",
        (
            actor["user_id"],
            "CASE_" + action,
            f"case:{number}",
            canonical_json(details),
            timestamp(),
        ),
    )


def rows(db, sql, args):
    items = db.execute(sql, args).fetchmany(501)
    if len(items) > 500:
        raise AuthError(409, "EVIDENCE_LIMIT")
    return [dict(row) for row in items]


def collect(db, call, event=None):
    events = rows(
        db,
        """SELECT id,call_id,event_type,severity,created_at,review_status,reviewer_id,reviewed_at
        FROM security_events WHERE call_id=? OR id=? ORDER BY created_at,id""",
        (call, event),
    )
    if not call:
        if not events:
            raise AuthError(404, "EVENT_NOT_FOUND")
        return {"events": events, "timeline": []}
    item = db.execute(
        """SELECT c.id,c.agent_id,c.created_at,c.decision,c.reason_code,c.action,
        c.dispatched_at,c.finished_at,c.execution_status,c.response_status,
        c.definition_id,d.version_no AS definition_version,d.definition_hash,
        t.public_name AS tool,r.server,c.policy_id,p.version_no AS policy_version,p.policy_hash,
        r.score,r.band,r.version AS risk_version,r.owner AS owner_at_admission,
        coalesce(o.channel,'UNKNOWN') AS channel,o.actor,
        a.id AS approval_id,a.status AS approval_status,a.reviewer_id,a.reviewed_at,a.consumed_at
        FROM tool_calls c LEFT JOIN call_origins o ON o.call_id=c.id
        LEFT JOIN risk_scores r ON r.call_id=c.id LEFT JOIN security_policies p ON p.id=c.policy_id
        LEFT JOIN tool_definitions d ON d.id=c.definition_id LEFT JOIN tools t ON t.id=d.tool_id
        LEFT JOIN approval_requests a ON a.call_id=c.id WHERE c.id=?""",
        (call,),
    ).fetchone()
    if not item:
        raise AuthError(404, "CALL_NOT_FOUND")
    timeline = rows(
        db,
        """SELECT id,created_at,event_code,user_id,outcome,details_json FROM audit_logs
        WHERE call_id=? ORDER BY created_at,id""",
        (call,),
    )
    for entry in timeline:
        entry["details"] = safe_details(entry.pop("details_json"))
    return {"call": dict(item), "events": events, "timeline": timeline}


def bundle(db, body):
    call = body.call_id
    if (call is None) == (body.event_id is None):
        raise AuthError(422, "ONE_SOURCE_REQUIRED")
    if body.event_id:
        event = db.execute(
            "SELECT call_id FROM security_events WHERE id=?", (body.event_id,)
        ).fetchone()
        if not event:
            raise AuthError(404, "EVENT_NOT_FOUND")
        call = event[0]
    first = collect(db, call, body.event_id)
    yield call, body.event_id, first
    if not call:
        return
    approval = first["call"]["approval_id"]
    if approval:
        linked = rows(
            db,
            """SELECT DISTINCT call_id FROM audit_logs WHERE event_code='TOOL_DISPATCH'
            AND json_extract(details_json,'$.approval_id')=? AND call_id<>?""",
            (approval, call),
        )
    else:
        linked = []
        for entry in first["timeline"]:
            ref = entry["details"].get("approval_id")
            if ref and entry["event_code"] == "TOOL_DISPATCH":
                linked = rows(db, "SELECT call_id FROM approval_requests WHERE id=?", (ref,))
    for row in linked:
        yield row["call_id"], None, collect(db, row["call_id"])


def capture(db, actor, number, body):
    if case(db, number)["closed"]:
        raise AuthError(409, "CASE_CLOSED")
    size = db.execute("SELECT count(*) FROM evidence WHERE case_id=?", (number,)).fetchone()[0]
    for call, event, data in bundle(db, body):
        size += 1
        if size > 50:
            raise AuthError(409, "EVIDENCE_LIMIT")
        now = timestamp()
        digest = fingerprint([number, call, event, now, data])
        identifier = db.execute(
            """INSERT INTO evidence(case_id,call_id,event_id,captured,snapshot,digest)
            VALUES (?,?,?,?,?,?)""",
            (number, call, event, now, canonical_json(data), digest),
        ).lastrowid
        log(db, actor, number, "CAPTURE", {"evidence": identifier, "digest": digest})
    return {"id": number}


@router.get("")
def listing(request: Request, offset: Annotated[int, Query(ge=0, le=1000000)] = 0):
    with authorized_session(request, "audit.read") as (db, actor):
        authorize(db, actor, READ)
        return rows(
            db,
            """SELECT id,investigator,severity,opened,closed FROM investigations
            ORDER BY id DESC LIMIT 25 OFFSET ?""",
            (offset,),
        )


@router.post("")
def create(request: Request, body: Capture):
    with authorized_session(request, "events.review", write=True) as (db, actor):
        authorize(db, actor, ("SECURITY_ADMIN",))
        number = db.execute(
            "INSERT INTO investigations(investigator,severity,opened) VALUES (?,?,?)",
            (actor["user_id"], body.severity, timestamp()),
        ).lastrowid
        log(db, actor, number, "OPEN", case(db, number))
        return capture(db, actor, number, body)


@router.post("/{number}/capture")
def append(request: Request, number: Identifier, body: Capture):
    with authorized_session(request, "events.review", write=True) as (db, actor):
        authorize(db, actor, ("SECURITY_ADMIN",))
        return capture(db, actor, number, body)


@router.post("/{number}/close")
def close(request: Request, number: Identifier, body: Resolution):
    with authorized_session(request, "events.review", write=True) as (db, actor):
        authorize(db, actor, ("SECURITY_ADMIN",))
        current = case(db, number)
        if current["investigator"] != actor["user_id"]:
            raise AuthError(403, "PERMISSION_DENIED")
        last = db.execute("SELECT max(id) FROM evidence WHERE case_id=?", (number,)).fetchone()[0]
        if current["closed"] or last != body.last_evidence:
            raise AuthError(409, "CASE_CHANGED")
        db.execute(
            "UPDATE investigations SET closed=?,finding=?,recommendation=? WHERE id=?",
            (timestamp(), body.finding, body.recommendation, number),
        )
        log(db, actor, number, "CLOSE", case(db, number))
        return {"id": number}


@router.post("/{number}/report")
def report(request: Request, number: Identifier, mode: Literal["view", "json", "pdf"] = "view"):
    with authorized_session(request, "audit.read", write=True) as (db, actor):
        authorize(db, actor, ("SECURITY_ADMIN", "AUDITOR"))
        if mode != "view":
            require_permission(db, actor, "reports.export")
        current = case(db, number)
        records = rows(db, "SELECT * FROM evidence WHERE case_id=? ORDER BY id", (number,))
        integrity = verify(db)
        anchors = {}
        for entry in db.execute(
            """SELECT details_json FROM audit_logs WHERE object_ref=?
            AND event_code='CASE_CAPTURE'""",
            (f"case:{number}",),
        ):
            detail = json.loads(entry[0])
            anchors[detail["evidence"]] = detail["digest"]
        valid = bool(records) and len(records) == len(anchors)
        for record in records:
            data = json.loads(record.pop("snapshot"))
            record["data"] = data
            expected = fingerprint(
                [number, record["call_id"], record["event_id"], record["captured"], data]
            )
            valid &= expected == record["digest"] == anchors.get(record["id"])
        latest = db.execute(
            """SELECT details_json FROM audit_logs WHERE object_ref=?
            AND event_code IN ('CASE_OPEN','CASE_CLOSE') ORDER BY id DESC LIMIT 1""",
            (f"case:{number}",),
        ).fetchone()
        payload = {
            "case_matches": bool(latest and json.loads(latest[0]) == current),
            "case": current,
            "evidence": records,
            "generated": timestamp(),
            "audit": integrity["status"],
            "snapshots_match": valid,
            "custody": [
                dict(row)
                for row in db.execute(
                    """SELECT id,user_id,event_code,created_at FROM audit_logs
                    WHERE object_ref=? ORDER BY id""",
                    (f"case:{number}",),
                )
            ],
        }
        digest = fingerprint(payload)
        log(db, actor, number, mode.upper(), {"digest": digest})
        return {"report": payload, "sha256": digest}
