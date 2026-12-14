"""Dispatch once after durable admission; release only an inspected result."""

import asyncio
import json
from time import perf_counter

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json
from app.gateway.context import require_unchanged
from app.inspection.responses import inspect_response
from app.policy_engine.store import active_policy
from app.services.agents import require_agent


def settings(db):
    limits = {}
    for key, maximum in (("tool_timeout_seconds", 10), ("max_response_bytes", 262144)):
        row = db.execute("SELECT value_json FROM system_settings WHERE key=?", (key,)).fetchone()
        value = json.loads(row[0]) if row else None
        if type(value) is not int or not 1 <= value <= maximum:
            raise AuthError(503, "EXECUTION_CONFIGURATION_INVALID")
        limits[key] = value
    return limits


def mark_dispatch(db, call_id, approval_id):
    changed = db.execute(
        """UPDATE tool_calls SET execution_status='DISPATCHED',response_status='NOT_RECEIVED',
        dispatched_at=?,finished_at=NULL,processing_ms=NULL
        WHERE id=? AND decision='ALLOW' AND execution_status='NOT_SENT'""",
        (timestamp(), call_id),
    ).rowcount
    if changed != 1:
        raise RuntimeError("Dispatch admission failed")
    _audit(db, call_id, "TOOL_DISPATCH", "DISPATCHED", {"approval_id": approval_id})


def _audit(db, call_id, event, outcome, details):
    db.execute(
        """INSERT INTO audit_logs
        (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        SELECT agent_id,id,?, ?,?,?,? FROM tool_calls WHERE id=?""",
        (event, f"call:{call_id}", outcome, canonical_json(details), timestamp(), call_id),
    )


def _finish(db, call_id, state, response, reason, elapsed):
    changed = db.execute(
        """UPDATE tool_calls SET execution_status=?,response_status=?,finished_at=?,processing_ms=?
        WHERE id=? AND execution_status='DISPATCHED'""",
        (state, response, timestamp(), elapsed, call_id),
    ).rowcount
    if changed != 1:
        raise RuntimeError("Execution record state changed")
    _audit(db, call_id, "TOOL_EXECUTION", state, {"reason": reason, "response": response})
    if response == "BLOCKED" or state == "UNKNOWN":
        db.execute(
            """INSERT INTO security_events
            (call_id,definition_id,event_type,severity,details_json,review_status,created_at)
            SELECT id,definition_id,?,'HIGH',?,'OPEN',? FROM tool_calls WHERE id=?""",
            (
                "RESPONSE_BLOCKED" if response == "BLOCKED" else "EXECUTION_UNKNOWN",
                canonical_json({"reason": reason}),
                timestamp(),
                call_id,
            ),
        )


def recover_interrupted(database):
    """Single-worker startup reconciliation; never resume a previous dispatch."""
    with database.session(write=True) as db:
        rows = db.execute(
            "SELECT id FROM tool_calls WHERE execution_status='DISPATCHED'"
        ).fetchall()
        for row in rows:
            _finish(db, row[0], "UNKNOWN", "ERROR", "INTERRUPTED_EXECUTION", None)


async def execute(request, admission, row, arguments, limits, started, policy, session_id):
    database = request.app.state.auth.database
    pool = request.app.state.stdio_pool
    authorization = request.headers["authorization"]
    credential = authorization.partition(" ")[2]
    call_id = admission["call_id"]
    state, response, reason = "UNKNOWN", "ERROR", "EXECUTION_UNKNOWN"
    released = None
    cancelled = False
    disconnect = False
    try:
        session = pool.connections[row["server_id"]].ready.result()
        upstream = await asyncio.wait_for(
            session.call_tool(row["name"], arguments),
            limits["tool_timeout_seconds"],
        )
        if upstream.isError:
            state, reason = "FAILED", "TOOL_EXECUTION_FAILED"
        else:
            state = "SUCCEEDED"
            try:
                schema = json.loads(row["definition_json"]).get("outputSchema")
                raw = upstream.model_dump(mode="json", by_alias=True, exclude_none=True)
                released = inspect_response(raw, schema, limits["max_response_bytes"], credential)
                response, reason = "RELEASED", "RESPONSE_RELEASED"
            except (AuthError, ValueError, TypeError, RecursionError) as error:
                response = "BLOCKED"
                reason = error.code if isinstance(error, AuthError) else "RESPONSE_INVALID"
    except asyncio.CancelledError:
        cancelled, disconnect = True, True
        reason = "EXECUTION_CANCELLED"
    except TimeoutError:
        disconnect = True
        reason = "EXECUTION_TIMEOUT"
    except Exception:
        disconnect = True
    # No result is released until the final outcome is durably recorded.
    with database.session(write=True) as db:
        if released is not None:
            try:
                agent = require_agent(db, authorization)
                request.app.state.mcp_sessions.require(session_id, agent["id"], credential)
                public_name = db.execute(
                    "SELECT tool_name FROM tool_calls WHERE id=?", (call_id,)
                ).fetchone()[0]
                require_unchanged(db, public_name, row)
                if pool.state(row["server_id"]) != "CONNECTED":
                    raise AuthError(403, "SERVER_NOT_CONNECTED")
                # A tightened response limit also applies before release.
                current_limit = settings(db)["max_response_bytes"]
                if len(canonical_json(released).encode("utf-8")) > current_limit:
                    raise AuthError(422, "RESPONSE_TOO_LARGE")
                if active_policy(db) != policy:
                    raise AuthError(403, "POLICY_CHANGED")
            except AuthError as error:
                released = None
                response, reason = "BLOCKED", error.code
        _finish(db, call_id, state, response, reason, (perf_counter() - started) * 1000)
    if disconnect:
        await pool.disconnect(row["server_id"])
    if cancelled:
        raise asyncio.CancelledError
    admission.update(
        execution_status=state,
        response_status=response,
        execution_reason=reason,
        payload=released,
    )
    return admission
