"""Authenticated readiness probe; no live tool invocation."""

import asyncio

from fastapi import APIRouter, Request

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session
from app.policy_engine.opa import trusted_source
from app.policy_engine.store import active_policy

router = APIRouter(tags=["Health"])


@router.get("/health/readiness")
async def readiness(request: Request):
    with authorized_session(request, "dashboard.read") as (db, _):
        db.execute("SELECT 1").fetchone()
    engine = request.app.state.opa
    try:
        decision = await asyncio.to_thread(
            engine.evaluate, trusted_source(), {"rules": []}, "decision"
        )
        opa_ok = decision == "DENY"
    except (AuthError, OSError):
        opa_ok = False
    with authorized_session(request, "dashboard.read") as (db, _):
        policy = active_policy(db)
        servers = db.execute("SELECT id FROM mcp_servers WHERE is_enabled=1").fetchall()
        connected = sum(
            request.app.state.stdio_pool.state(row[0]) == "CONNECTED" for row in servers
        )
    return {
        "database_readable": True,
        "opa_probe_passed": opa_ok,
        "valid_active_policy": policy is not None,
        "connected_enabled_servers": connected,
        "prerequisites_met": opa_ok and policy is not None and connected > 0,
        "checked_at": timestamp(),
    }
