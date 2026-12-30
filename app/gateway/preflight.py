"""Fail-closed admission and durable dispatch authorization."""

import asyncio
import json
from time import perf_counter
from uuid import uuid4

from app.approvals import store as approvals
from app.audit.integrity import allow_audit_mutation
from app.audit.observability import record_denial
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery import store
from app.discovery.catalog import read_catalog
from app.discovery.definitions import canonical_json, fingerprint, inspect_definition
from app.gateway.context import current_tool, require_unchanged
from app.gateway.execution import execute, mark_dispatch, settings
from app.gateway.identity import gateway_agent, gateway_credential
from app.gateway.risk import assess, calculate
from app.gateway.threat_response import contain, enabled, needs_review
from app.inspection.responses import check_output_schema
from app.policy_engine.store import active_policy
from app.validators.arguments import validate_arguments


def _check(row, arguments):
    if row is None:
        raise AuthError(403, "TOOL_NOT_AVAILABLE")
    if row["status"] != "ACTIVE" or not row["is_enabled"] or row["definition_id"] is None:
        raise AuthError(403, "TOOL_NOT_AVAILABLE")
    document = json.loads(row["definition_json"])
    try:
        digest = inspect_definition(document).digest
    except AuthError as error:
        raise AuthError(403, "DEFINITION_CHANGED") from error
    if digest != row["definition_hash"]:
        raise AuthError(403, "DEFINITION_CHANGED")
    return validate_arguments(document, row["resource_binding_json"], arguments)


def _record(
    db,
    agent_id,
    rpc_id,
    name,
    arguments,
    row,
    action,
    resource,
    reason,
    started,
    decision,
    policy_id,
    approval_id=None,
):
    call_id = str(uuid4())
    definition_id = row["definition_id"] if row is not None else None
    now = timestamp()
    db.execute(
        """INSERT INTO tool_calls
        (id,agent_id,rpc_id,tool_name,definition_id,policy_id,arguments_hash,arguments_safe_json,
        resource_key,action,
        decision,reason_code,execution_status,response_status,created_at,finished_at,processing_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'NOT_SENT','ERROR',?,?,?)""",
        (
            call_id,
            agent_id,
            canonical_json(rpc_id),
            name,
            definition_id,
            policy_id,
            fingerprint(arguments),
            approvals.safe_summary(arguments, resource) if decision == "REQUIRE_APPROVAL" else None,
            fingerprint(resource) if resource is not None else None,
            action,
            decision,
            reason,
            now,
            now,
            (perf_counter() - started) * 1000,
        ),
    )
    db.execute(
        """INSERT INTO audit_logs
        (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,'TOOL_CALL',?,?,?,?)""",
        (agent_id, call_id, f"call:{call_id}", decision, canonical_json({"reason": reason}), now),
    )
    return {
        "call_id": call_id,
        "reason": reason,
        "decision": decision,
        "approval_id": approval_id,
    }


async def admit(request, rpc_id, name, arguments, session_id, approval_id=None):
    """Evaluate policy after preflight and dispatch only after commit."""
    database = request.app.state.auth.database
    pool = request.app.state.stdio_pool
    started = perf_counter()
    async with pool.lock:
        with database.session() as db:
            agent = gateway_agent(db, request)
            request.app.state.mcp_sessions.require(
                session_id, agent["id"], gateway_credential(request)
            )
            row = current_tool(db, name)
            action = resource = None
            try:
                action, resource = _check(row, arguments)
                reason = "POLICY_UNAVAILABLE"
            except AuthError as error:
                reason = error.code
        stored_mismatch = reason == "DEFINITION_CHANGED"
        if reason == "POLICY_UNAVAILABLE":
            server_id = row["server_id"]
            if pool.state(server_id) != "CONNECTED" or row["profile_key"] not in pool.profiles:
                reason = "SERVER_NOT_CONNECTED"
            else:
                try:
                    session = pool.connections[server_id].ready.result()
                    items = await asyncio.wait_for(read_catalog(session), 10)
                    live = next((item for item in items if item.name == row["name"]), None)
                    if live is None or live.digest != row["definition_hash"]:
                        reason = "DEFINITION_CHANGED"
                    with database.session(write=True) as db:
                        store.synchronize(db, None, server_id, items)
                except Exception:
                    reason = "DISCOVERY_FAILED"
                    try:
                        with database.session(write=True) as db:
                            store.fail_discovery(db, None, server_id, reason)
                    finally:
                        await pool.disconnect(server_id)
        policy = None
        decision = "DENY"
        if reason == "POLICY_UNAVAILABLE":
            with database.session() as db:
                policy = active_policy(db)
            if policy is not None:
                target = {
                    "agent_id": agent["id"],
                    "tool_name": name,
                    "definition_hash": row["definition_hash"],
                    "action": action,
                    "resource": resource,
                    "rules": policy["rules"],
                }
                try:
                    decision = await asyncio.to_thread(
                        request.app.state.opa.evaluate, policy["rego_source"], target, "decision"
                    )
                    reason = {
                        "ALLOW": "POLICY_ALLOW",
                        "DENY": "POLICY_DENY",
                        "REQUIRE_APPROVAL": "APPROVAL_REQUIRED",
                    }[decision]
                except (AuthError, KeyError):
                    decision, reason = "DENY", "POLICY_UNAVAILABLE"
        with database.session(write=True) as db:
            agent = gateway_agent(db, request)
            request.app.state.mcp_sessions.require(
                session_id, agent["id"], gateway_credential(request)
            )
            if stored_mismatch:
                store.fail_discovery(db, None, row["server_id"], reason)
            if policy is not None:
                try:
                    current = require_unchanged(db, name, row)
                    current_action, current_resource = _check(current, arguments)
                    if (
                        current["definition_id"] != row["definition_id"]
                        or current_action != action
                        or current_resource != resource
                    ):
                        raise AuthError(403, "DEFINITION_CHANGED")
                    latest = active_policy(db)
                    if latest is None or latest != policy:
                        raise AuthError(403, "POLICY_CHANGED")
                except AuthError as error:
                    decision, reason = "DENY", error.code
            limits = None
            if decision in ("ALLOW", "REQUIRE_APPROVAL"):
                try:
                    limits = settings(db)
                    check_output_schema(json.loads(row["definition_json"]).get("outputSchema"))
                    if pool.state(row["server_id"]) != "CONNECTED":
                        raise AuthError(503, "SERVER_NOT_CONNECTED")
                except AuthError as error:
                    decision, reason = "DENY", error.code
            dashboard_session = getattr(request.state, "dashboard_session_id", None)
            snapshot = calculate(db, reason, agent, row, action, resource, dashboard_session)
            if decision == "ALLOW":
                if dashboard_session is None and request.app.state.direct_review:
                    decision, reason = "REQUIRE_APPROVAL", "DIRECT_REVIEW"
                elif enabled() and needs_review(db, snapshot[0], approval_id, agent["id"]):
                    decision, reason = "REQUIRE_APPROVAL", "RISK_REVIEW"
            accepted_id = None
            if decision == "REQUIRE_APPROVAL" and approval_id is not None:
                try:
                    approvals.consume(
                        db,
                        approval_id,
                        {
                            "agent_id": agent["id"],
                            "tool_name": name,
                            "definition_id": row["definition_id"],
                            "policy_id": policy["id"],
                            "arguments_hash": fingerprint(arguments),
                            "resource_key": fingerprint(resource),
                            "action": action,
                        },
                        dashboard_session=dashboard_session,
                    )
                    decision, reason = "ALLOW", "APPROVAL_CONSUMED"
                    accepted_id = approval_id
                except AuthError as error:
                    decision, reason = "DENY", error.code
            elif decision == "ALLOW" and approval_id is not None:
                decision, reason = "DENY", "APPROVAL_NOT_REQUIRED"
            result = _record(
                db,
                agent["id"],
                rpc_id,
                name,
                arguments,
                row,
                action,
                resource,
                reason,
                started,
                decision,
                policy["id"] if policy else None,
                accepted_id,
            )
            if decision == "REQUIRE_APPROVAL":
                try:
                    item = approvals.create(
                        db, result["call_id"], agent["id"], dashboard_session=dashboard_session
                    )
                    result["approval_id"] = item["id"]
                except AuthError as error:
                    db.execute(
                        "UPDATE tool_calls SET decision='DENY',reason_code=?, "
                        "arguments_safe_json=NULL WHERE id=?",
                        (error.code, result["call_id"]),
                    )
                    with allow_audit_mutation(db, "correction"):
                        db.execute(
                            "UPDATE audit_logs SET outcome='DENY',details_json=? WHERE call_id=?",
                            (canonical_json({"reason": error.code}), result["call_id"]),
                        )
                    result.update(decision="DENY", reason=error.code)
            channel = "DASHBOARD" if dashboard_session is not None else "MCP_BEARER"
            actor = agent["owner_id"] if dashboard_session is not None else None
            db.execute(
                "INSERT INTO call_origins VALUES (?,?,?)", (result["call_id"], channel, actor)
            )
            assess(db, result, agent, row, snapshot)
            held = False
            if result["decision"] == "DENY":
                record_denial(db, result["call_id"], result["reason"])
                held = contain(db, agent["id"], result)
            if decision == "ALLOW":
                mark_dispatch(db, result["call_id"], accepted_id)
        if held:
            request.app.state.mcp_sessions.revoke_agent(agent["id"])
            result["contained"] = True
        if decision == "ALLOW":
            return await execute(
                request, result, row, arguments, limits, started, policy, session_id
            )
        return result
