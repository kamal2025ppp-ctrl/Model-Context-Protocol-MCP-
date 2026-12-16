"""Human approval queue and review API."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.approvals import store
from app.authorization.permissions import authorized_session
from app.schemas.approvals import ApprovalReview, ApprovalStatus

router = APIRouter(prefix="/approvals", tags=["Human approvals"])
READ = ("approvals.read", "approvals.status")
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("")
def list_requests(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    status: ApprovalStatus | None = None,
    agent_id: Annotated[int | None, Query(gt=0)] = None,
) -> dict:
    with authorized_session(request, READ) as (db, _):
        return store.list_requests(db, offset, limit, status, agent_id)


@router.get("/stats")
def stats(request: Request) -> dict:
    with authorized_session(request, READ) as (db, _):
        return store.stats(db)


@router.get("/my-decisions")
def my_decisions(request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    with authorized_session(request, "approvals.review") as (db, actor):
        return store.my_decisions(db, actor["user_id"], offset, limit)


@router.get("/{approval_id}")
def detail(approval_id: str, request: Request) -> dict:
    with authorized_session(request, READ) as (db, _):
        return store.detail(db, approval_id)


def _review(approval_id, body, request, status):
    with authorized_session(request, "approvals.review", write=True) as (db, actor):
        return store.review(db, actor["user_id"], approval_id, body.note, status)


@router.post("/{approval_id}/approve")
def approve(approval_id: str, body: ApprovalReview, request: Request) -> dict:
    return _review(approval_id, body, request, "APPROVED")


@router.post("/{approval_id}/reject")
def reject(approval_id: str, body: ApprovalReview, request: Request) -> dict:
    return _review(approval_id, body, request, "REJECTED")


@router.post("/{approval_id}/revoke")
def revoke(approval_id: str, body: ApprovalReview, request: Request) -> dict:
    return _review(approval_id, body, request, "INVALIDATED")
