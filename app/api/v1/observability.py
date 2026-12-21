"""Read-only call/audit APIs and controlled security-event review."""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from app.audit import observability as logs
from app.audit.integrity import verify
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session
from app.discovery.definitions import canonical_json
from app.models.states import Decision, EventSeverity, EventStatus, ExecutionStatus, ResponseStatus
from app.schemas.observability import EventReview

router = APIRouter(tags=["Security events and audit"])
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]
Time = Annotated[str | None, Query(max_length=40)]
Identifier = Annotated[int | None, Query(gt=0, le=9223372036854775807)]
Code = Annotated[str | None, Query(max_length=80)]
CallId = Annotated[str | None, Query(max_length=36)]


@router.get("/calls")
def calls(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    start: Time = None,
    end: Time = None,
    agent_id: Identifier = None,
    tool_name: Annotated[str | None, Query(max_length=128)] = None,
    decision: Decision | None = None,
    execution_status: ExecutionStatus | None = None,
    response_status: ResponseStatus | None = None,
) -> dict:
    with authorized_session(request, "calls.read") as (db, _):
        return logs.calls(
            db,
            offset,
            limit,
            start,
            end,
            agent_id=agent_id,
            tool_name=tool_name,
            decision=decision,
            execution_status=execution_status,
            response_status=response_status,
        )


@router.get("/calls/{call_id}")
def call_detail(call_id: str, request: Request) -> dict:
    with authorized_session(request, "calls.read") as (db, _):
        return logs.call_detail(db, call_id)


@router.get("/calls/{call_id}/validation")
def validation(call_id: str, request: Request) -> dict:
    with authorized_session(request, "calls.read") as (db, _):
        item = logs.call_detail(db, call_id)
        return {
            key: item[key]
            for key in ("id", "definition_id", "policy_id", "decision", "reason_code")
        }


@router.get("/calls/{call_id}/response")
def response(call_id: str, request: Request) -> dict:
    with authorized_session(request, "calls.read") as (db, _):
        item = logs.call_detail(db, call_id)
        return {
            key: item[key]
            for key in ("id", "execution_status", "response_status", "finished_at", "processing_ms")
        }


@router.get("/calls/{call_id}/timeline")
@router.get("/audit/trace/{call_id}")
def trace(call_id: str, request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    with authorized_session(request, "audit.read") as (db, _):
        item = logs.call_detail(db, call_id)
        return {
            "call": item,
            "audit": logs.audit(db, offset, limit, call_id=call_id),
            "events": logs.events(db, offset, limit, call_id=call_id),
        }


@router.get("/decisions/statistics")
def decision_stats(request: Request, start: Time = None, end: Time = None) -> dict:
    with authorized_session(request, "calls.read") as (db, _):
        return logs.grouped(
            db, " FROM tool_calls", "decision", [state.value for state in Decision], start, end
        )


def _decisions(request, decision, offset, limit, start, end):
    with authorized_session(request, "calls.read") as (db, _):
        return logs.calls(db, offset, limit, start, end, decision=decision)


@router.get("/decisions/allowed")
def allowed(
    request: Request, offset: Offset = 0, limit: Limit = 25, start: Time = None, end: Time = None
) -> dict:
    return _decisions(request, "ALLOW", offset, limit, start, end)


@router.get("/decisions/denied")
def denied(
    request: Request, offset: Offset = 0, limit: Limit = 25, start: Time = None, end: Time = None
) -> dict:
    return _decisions(request, "DENY", offset, limit, start, end)


@router.get("/decisions/pending")
def pending(
    request: Request, offset: Offset = 0, limit: Limit = 25, start: Time = None, end: Time = None
) -> dict:
    return _decisions(request, "REQUIRE_APPROVAL", offset, limit, start, end)


@router.get("/events")
def events(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    start: Time = None,
    end: Time = None,
    severity: EventSeverity | None = None,
    review_status: EventStatus | None = None,
    event_type: Code = None,
    call_id: CallId = None,
) -> dict:
    with authorized_session(request, "events.read") as (db, _):
        return logs.events(
            db,
            offset,
            limit,
            start,
            end,
            severity=severity,
            review_status=review_status,
            event_type=event_type,
            call_id=call_id,
        )


@router.get("/events/stats")
def event_stats(request: Request, start: Time = None, end: Time = None) -> dict:
    with authorized_session(request, "events.read") as (db, _):
        return {
            "severity": logs.grouped(
                db,
                " FROM security_events",
                "severity",
                [state.value for state in EventSeverity],
                start,
                end,
            ),
            "review_status": logs.grouped(
                db,
                " FROM security_events",
                "review_status",
                [state.value for state in EventStatus],
                start,
                end,
            ),
        }


@router.get("/events/{event_id}")
def event_detail(event_id: int, request: Request) -> dict:
    with authorized_session(request, "events.read") as (db, _):
        return logs.event_detail(db, event_id)


@router.post("/events/{event_id}/acknowledge")
def acknowledge(event_id: int, body: EventReview, request: Request) -> dict:
    with authorized_session(request, "events.review", write=True) as (db, actor):
        return logs.review_event(db, actor["user_id"], event_id, "ACKNOWLEDGED", body.reason)


@router.post("/events/{event_id}/resolve")
def resolve(event_id: int, body: EventReview, request: Request) -> dict:
    with authorized_session(request, "events.review", write=True) as (db, actor):
        return logs.review_event(db, actor["user_id"], event_id, "CLOSED", body.reason)


@router.get("/audit")
def audit(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    start: Time = None,
    end: Time = None,
    user_id: Identifier = None,
    agent_id: Identifier = None,
    call_id: CallId = None,
    event_code: Code = None,
    outcome: Code = None,
) -> dict:
    with authorized_session(request, "audit.read") as (db, _):
        return logs.audit(
            db,
            offset,
            limit,
            start,
            end,
            user_id=user_id,
            agent_id=agent_id,
            call_id=call_id,
            event_code=event_code,
            outcome=outcome,
        )


@router.get("/audit/export")
def export(
    request: Request,
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    start: Time = None,
    end: Time = None,
    event_code: Code = None,
    call_id: CallId = None,
    user_id: Identifier = None,
    agent_id: Identifier = None,
    outcome: Code = None,
):
    with authorized_session(request, "reports.export") as (db, _):
        result = logs.audit(
            db,
            offset,
            limit,
            start,
            end,
            event_code=event_code,
            call_id=call_id,
            user_id=user_id,
            agent_id=agent_id,
            outcome=outcome,
        )
        return JSONResponse(
            result, headers={"Content-Disposition": 'attachment; filename="sentinel-audit.json"'}
        )


@router.post("/audit/integrity")
def audit_integrity(request: Request) -> dict:
    with authorized_session(request, "audit.read", write=True) as (db, _):
        result = verify(db)
        now = timestamp()
        if (
            result["status"] == "INVALID"
            and not db.execute(
                """SELECT 1 FROM security_events WHERE event_type='AUDIT_INTEGRITY_FAILED'
            AND review_status<>'CLOSED' LIMIT 1"""
            ).fetchone()
        ):
            db.execute(
                """INSERT INTO security_events
                (event_type,severity,details_json,review_status,created_at)
                VALUES ('AUDIT_INTEGRITY_FAILED','HIGH',?,'OPEN',?)""",
                (canonical_json({"reason": result["reason"]}), now),
            )
        return {
            "status": result["status"],
            "checked_entries": result["checked_entries"],
            "checked_at": now,
            "anchored": False,
        }


@router.get("/audit/{log_id}")
def audit_detail(log_id: int, request: Request) -> dict:
    with authorized_session(request, "audit.read") as (db, _):
        return logs.audit_detail(db, log_id)
