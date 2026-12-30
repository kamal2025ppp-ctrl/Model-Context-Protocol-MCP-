"""Read-through inbox. Receipts never confer access to the underlying records."""

import json
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.approvals.store import _current
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session, require_permission

router = APIRouter(prefix="/notifications")
GRANTS = {
    "SYSTEM_ADMIN": "servers.manage",
    "SECURITY_ADMIN": "events.read",
    "AUDITOR": "events.read",
    "APPROVER": "approvals.review",
    "OPERATOR": "servers.operate",
}
WINDOW = 30 * 86400
EVENTS = """SELECT 'events' AS page, e.id AS ref,
    CASE WHEN event_type IN ('RISK_HIGH','RISK_CRITICAL','AUDIT_INTEGRITY_FAILED',
        'SECURITY_CONTROL_FAILURE','UNAUTHORIZED_TOOL_CALL','INVALID_ARGUMENTS',
        'AUTO_AGENT_CONTAINED')
        THEN event_type ELSE 'SECURITY_EVENT' END AS kind,
    severity AS priority,created_at AS stamp,review_status AS state,e.id AS source_id
    FROM security_events e WHERE created_at>=:since"""
SERVERS = """SELECT 'servers' AS page,s.id AS ref,l.event_code AS kind,
    CASE WHEN outcome='FAILED' THEN 'HIGH' ELSE 'LOW' END AS priority,
    l.created_at AS stamp,l.outcome AS state,l.id AS source_id
    FROM audit_logs l JOIN mcp_servers s ON l.object_ref='server:'||s.id
    WHERE l.created_at>=:since AND event_code IN ('SERVER_CONNECT','SERVER_DISCONNECT','SERVER_TEST')
    AND outcome IN ('FAILED','SUCCESS')"""
REQUESTS = """ FROM approval_requests p JOIN tool_calls c ON c.id=p.call_id
    JOIN agents g ON g.id=c.agent_id LEFT JOIN risk_scores r ON r.call_id=c.id"""


def source(db, actor, params):
    role = actor["role"]
    require_permission(db, actor, GRANTS[role])
    if role == "SECURITY_ADMIN":
        return EVENTS
    if role == "AUDITOR":
        require_permission(db, actor, "audit.read")
        return EVENTS + " AND event_type='AUDIT_INTEGRITY_FAILED'"
    if role == "SYSTEM_ADMIN":
        require_permission(db, actor, "events.read")
        return (
            SERVERS
            + " AND outcome='FAILED' UNION ALL "
            + EVENTS
            + " AND event_type IN ('SECURITY_CONTROL_FAILURE','AUDIT_INTEGRITY_FAILED','AUTO_AGENT_CONTAINED')"
        )
    if role == "OPERATOR":
        require_permission(db, actor, "servers.read")
        return (
            SERVERS
            + " AND l.user_id=:user UNION ALL "
            + """SELECT 'receipt',p.id,'REQUEST_RESULT','MEDIUM',
            coalesce(p.consumed_at,p.reviewed_at,p.created_at),p.status,p.id"""
            + REQUESTS
            + """ WHERE r.owner=:user AND g.owner_id=:user AND p.dashboard_session_id IS NULL
            AND p.status IN ('APPROVED','REJECTED','EXPIRED','CONSUMED','INVALIDATED')
            AND coalesce(p.consumed_at,p.reviewed_at,p.created_at)>=:since"""
        )
    require_permission(db, actor, "approvals.read")
    pending = (
        REQUESTS
        + """ WHERE p.status='PENDING' AND p.expires_at>:now
        AND p.created_at>=:since AND g.owner_id<>:user AND coalesce(r.owner,g.owner_id)<>:user
        AND c.decision='REQUIRE_APPROVAL' AND c.execution_status='NOT_SENT'"""
    )
    rows = db.execute(
        "SELECT p.id,c.definition_id,c.policy_id,c.agent_id,c.tool_name" + pending, params
    )

    params["eligible"] = json.dumps([row["id"] for row in rows if _current(db, row)])
    return (
        """SELECT 'approvals' AS page,p.id AS ref,'REQUEST_PENDING' AS kind,
        CASE WHEN r.band>=2 THEN 'HIGH' ELSE 'MEDIUM' END AS priority,
        p.created_at AS stamp,p.status AS state,p.id AS source_id"""
        + pending
        + " AND p.id IN (SELECT value FROM json_each(:eligible))"
    )


def inbox(db, actor):
    params = {
        "user": actor["user_id"],
        "role": actor["role"],
        "now": timestamp(),
        "since": timestamp(-WINDOW),
    }
    query = source(db, actor, params)
    return (
        "WITH visible AS ("
        + query
        + """), keyed AS (SELECT *,audit_digest(page,ref,kind,stamp,source_id,
            CASE WHEN page='events' THEN '' ELSE state END) AS token FROM visible),
        inbox AS (SELECT k.*,n.read_at FROM keyed k LEFT JOIN notification_reads n
            ON n.user_id=:user AND n.role=:role AND n.notice=k.token) """
    ), params


@router.get("")
def notifications(
    request: Request,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    unread: bool = False,
    count_only: bool = False,
):
    with authorized_session(request, tuple(GRANTS.values())) as (db, actor):
        sql, params = inbox(db, actor)
        total, count = db.execute(
            sql + "SELECT count(*),count(*) FILTER(WHERE read_at IS NULL) FROM inbox", params
        ).fetchone()
        if count_only:
            return {"unread": count}
        params["offset"] = offset
        rows = db.execute(
            sql
            + "SELECT page,ref,kind,priority,stamp,state,token,read_at FROM inbox "
            + ("WHERE read_at IS NULL " if unread else "")
            + "ORDER BY stamp DESC,token DESC LIMIT 20 OFFSET :offset",
            params,
        )
        return {"unread": count, "total": total, "items": [dict(row) for row in rows]}


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    token: str = Field(pattern="^[a-f0-9]{64}$")
    read: bool


@router.post("/receipt")
def receipt(request: Request, body: Receipt):
    with authorized_session(request, tuple(GRANTS.values()), write=True) as (db, actor):
        sql, params = inbox(db, actor)
        params["token"] = body.token
        if not db.execute(sql + "SELECT 1 FROM inbox WHERE token=:token", params).fetchone():
            raise AuthError(404, "NOTICE_UNAVAILABLE")
        db.execute("DELETE FROM notification_reads WHERE read_at<:since", params)
        if body.read:
            db.execute(
                "INSERT OR IGNORE INTO notification_reads VALUES (:user,:role,:token,:now)", params
            )
        else:
            db.execute(
                "DELETE FROM notification_reads WHERE user_id=:user "
                "AND role=:role AND notice=:token",
                params,
            )
        return {"read": body.read}
