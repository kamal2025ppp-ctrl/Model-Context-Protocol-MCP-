"""Dashboard and bounded redacted reports."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from app.analytics import reports
from app.audit import observability as logs
from app.authorization.permissions import authorized_session

router = APIRouter(tags=["Dashboard and reports"])
Time = Annotated[str | None, Query(max_length=40)]
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]
ReportKind = Literal["security", "performance", "decisions", "tools", "agents"]
SUMMARY = {
    "security": reports.security_report,
    "performance": reports.performance_report,
    "decisions": reports.decision_report,
}


@router.get("/dashboard/overview")
def overview(request: Request, start: Time = None, end: Time = None) -> dict:
    with authorized_session(request, "dashboard.read") as (db, _):
        return reports.overview(db, reports.period(start, end))


@router.get("/dashboard/charts")
def charts(request: Request, start: Time = None, end: Time = None) -> dict:
    with authorized_session(request, "dashboard.read") as (db, _):
        return reports.charts(db, reports.period(start, end))


@router.get("/dashboard/activity")
def activity(request: Request, offset: Offset = 0, limit: Limit = 10) -> dict:
    with authorized_session(request, "dashboard.read") as (db, _):
        return {
            "calls": logs.calls(db, offset, limit),
            "events": logs.events(db, offset, limit),
            "audit": logs.audit(db, offset, limit),
        }


@router.get("/dashboard/system-status")
async def system_status(request: Request) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, "dashboard.read") as (db, _):
            return reports.components(db, pool, request.app.state.opa)


def _report(db, kind, start, end, offset, limit):
    window = reports.period(start, end)
    if kind in SUMMARY:
        return SUMMARY[kind](db, window)
    return reports.entity_report(db, window, kind, offset, limit)


@router.get("/reports/export")
def export(
    request: Request,
    kind: ReportKind,
    start: Time = None,
    end: Time = None,
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
):
    with authorized_session(request, "reports.export") as (db, _):
        payload = _report(db, kind, start, end, offset, limit)
        return JSONResponse(
            payload,
            headers={"Content-Disposition": f'attachment; filename="sentinel-{kind}.json"'},
        )


@router.get("/reports/{kind}")
def report(
    kind: ReportKind,
    request: Request,
    start: Time = None,
    end: Time = None,
    offset: Offset = 0,
    limit: Limit = 25,
) -> dict:
    with authorized_session(request, "reports.read") as (db, _):
        return _report(db, kind, start, end, offset, limit)
