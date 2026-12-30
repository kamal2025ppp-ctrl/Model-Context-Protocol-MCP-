"""Versioned rules and independent human review before early release."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session, require_permission
from app.discovery.definitions import canonical_json
from app.gateway.threat_response import enabled, rules
from app.services.agents import invalidate

router = APIRouter(prefix="/threat-response", tags=["Threat response"])


class Rule(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    version: int = Field(ge=1, le=2**63 - 2)
    threshold: int = Field(ge=2, le=50)
    window_seconds: int = Field(ge=10, le=3600)
    hold_minutes: int = Field(ge=0, le=1440)
    review_score: int = Field(ge=1, le=100)


@router.get("")
def overview(request: Request, offset: Annotated[int, Query(ge=0, le=1000000)] = 0):
    with authorized_session(request, "events.read") as (db, _):
        now = timestamp()
        rows = db.execute(
            """SELECT h.*,e.id AS event_id,e.review_status,
            (h.released_at IS NULL AND (h.until_at IS NULL OR h.until_at>?)) AS held
            FROM agent_holds h LEFT JOIN security_events e ON e.call_id=h.call_id
            AND e.event_type='AUTO_AGENT_CONTAINED'
            ORDER BY held DESC,h.started_at DESC,h.agent_id LIMIT 21 OFFSET ?""",
            (now, offset),
        ).fetchall()
        return {
            "enabled": enabled(),
            "direct_review": request.app.state.direct_review,
            "rules": rules(db),
            "items": [dict(row) for row in rows[:20]],
            "more": len(rows) > 20,
        }


@router.put("")
def configure(request: Request, body: Rule):
    with authorized_session(request, "policy.activate", write=True) as (db, actor):
        require_permission(db, actor, "events.read")
        changed = db.execute(
            """UPDATE response_rules SET version=version+1,threshold=:threshold,
            window_seconds=:window_seconds,hold_minutes=:hold_minutes,review_score=:review_score
            WHERE id=1 AND version=:version""",
            body.model_dump(),
        ).rowcount
        if not changed:
            raise AuthError(409, "RESPONSE_RULE_CHANGED")
        updated = rules(db)
        db.execute(
            """INSERT INTO audit_logs(user_id,event_code,outcome,details_json,created_at)
            VALUES (?,'RESPONSE_RULE_UPDATED','SUCCESS',?,?)""",
            (actor["user_id"], canonical_json(updated), timestamp()),
        )
        return updated


@router.post("/{call_id}/release")
def release(request: Request, call_id: UUID):
    with authorized_session(request, "agents.manage", write=True) as (db, actor):
        require_permission(db, actor, "events.read")
        now = timestamp()
        row = db.execute(
            """SELECT h.agent_id FROM agent_holds h JOIN security_events e ON e.call_id=h.call_id
            WHERE h.call_id=? AND h.released_at IS NULL AND (h.until_at IS NULL OR h.until_at>?)
            AND e.event_type='AUTO_AGENT_CONTAINED' AND e.review_status='CLOSED'
            AND e.reviewer_id<>?""",
            (str(call_id), now, actor["user_id"]),
        ).fetchone()
        if not row:
            raise AuthError(409, "HOLD_NOT_RELEASABLE")
        agent = row["agent_id"]
        db.execute("UPDATE agent_holds SET released_at=? WHERE agent_id=?", (now, agent))
        invalidate(db, agent)
        db.execute(
            """INSERT INTO audit_logs
            (user_id,agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
            VALUES (?,?,?,'AGENT_HOLD_RELEASED',?,'SUCCESS','{}',?)""",
            (actor["user_id"], agent, str(call_id), f"agent:{agent}", now),
        )
        return {"released": True}
