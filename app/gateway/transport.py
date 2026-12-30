"""Local Streamable HTTP JSON-response subset of MCP 2025-11-25."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from mcp.types import InitializeResult, ServerCapabilities

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery.definitions import NAME
from app.gateway.identity import gateway_agent, gateway_credential, security_header
from app.gateway.messages import MAX_BYTES, RpcError, decode, error_response, result
from app.gateway.preflight import admit
from app.gateway.visibility import visible_tools
from app.mcp_adapter.stdio_pool import PROTOCOL

router = APIRouter(tags=["MCP gateway"])


def _identity(request):
    origin = security_header(request, "origin", 403, "ORIGIN_INVALID")
    if not hasattr(request.state, "dashboard_agent") and origin not in (
        None,
        request.app.state.origin,
    ):
        raise AuthError(403, "ORIGIN_INVALID")
    database = request.app.state.auth.database
    try:
        with database.session() as db:
            agent = gateway_agent(db, request)
    except AuthError:
        if request.app.state.rate_guard.sample_denial():
            with database.session(write=True) as db:
                db.execute(
                    """INSERT INTO security_events
                    (event_type,severity,details_json,review_status,created_at)
                    VALUES ('MCP_AUTHENTICATION_DENIED','MEDIUM','{}','OPEN',?)""",
                    (timestamp(),),
                )
        raise
    return agent, gateway_credential(request)


def _session(request, agent, credential):
    if request.headers.get("mcp-protocol-version") != PROTOCOL:
        raise AuthError(400, "PROTOCOL_VERSION_INVALID")
    return request.app.state.mcp_sessions.require(
        request.headers.get("mcp-session-id"), agent["id"], credential
    )


async def _read(request):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise AuthError(413, "REQUEST_TOO_LARGE")
        data.extend(chunk)
    return bytes(data)


@router.post("/mcp")
async def post(request: Request):
    request.app.state.rate_guard.ingress()
    agent, _ = _identity(request)
    request.app.state.rate_guard.agent(agent["id"])
    with request.app.state.admission_limit.reserve(agent["id"]):
        return await _post(request)


async def _post(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise AuthError(415, "CONTENT_TYPE_INVALID")
    accept = request.headers.get("accept", "")
    media_types = {value.split(";")[0].strip().lower() for value in accept.split(",")}
    if not {"application/json", "text/event-stream"} <= media_types:
        raise AuthError(406, "ACCEPT_INVALID")
    try:
        try:
            body = await asyncio.wait_for(_read(request), timeout=10)
        except TimeoutError as error:
            raise AuthError(408, "REQUEST_TIMEOUT") from error
        # The bearer may have expired or been revoked while the body was received.
        agent, credential = _identity(request)
        message = decode(body)
        method = message["method"]
        params = message.get("params", {})
        request_id = message.get("id")
        notification = "id" not in message
        if method == "initialize":
            if notification or request.headers.get("mcp-session-id"):
                raise RpcError(-32600, "Invalid initialize", request_id)
            if (
                params.get("protocolVersion") != PROTOCOL
                or not isinstance(params.get("capabilities"), dict)
                or not isinstance(params.get("clientInfo"), dict)
                or not isinstance(params["clientInfo"].get("name"), str)
                or not isinstance(params["clientInfo"].get("version"), str)
            ):
                raise RpcError(-32602, "Unsupported initialization", request_id)
            # SDK validates the published initialization result contract.
            payload = InitializeResult.model_validate(
                {
                    "protocolVersion": PROTOCOL,
                    "capabilities": ServerCapabilities(tools={"listChanged": False}),
                    "serverInfo": {"name": "MCP Sentinel", "version": "0.1.0"},
                }
            ).model_dump(mode="json", by_alias=True, exclude_none=True)
            sid = request.app.state.mcp_sessions.create(agent["id"], credential)
            return JSONResponse(result(request_id, payload), headers={"Mcp-Session-Id": sid})
        session = _session(request, agent, credential)
        if method == "notifications/initialized" and notification:
            session.initialized = True
            return Response(status_code=202)
        if notification:
            return Response(status_code=202)
        if method == "ping":
            return JSONResponse(result(request_id, {}))
        if not session.initialized:
            raise RpcError(-32600, "Session not initialized", request_id)
        if method == "tools/list":
            if params.get("cursor") is not None:
                raise RpcError(-32602, "Invalid cursor", request_id)
            return JSONResponse(result(request_id, {"tools": await visible_tools(request)}))
        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments", {})
            if (
                not isinstance(name, str)
                or not NAME.fullmatch(name)
                or not isinstance(arguments, dict)
                or set(params) - {"name", "arguments", "_meta"}
            ):
                raise RpcError(-32602, "Invalid tool call", request_id)
            meta = params.get("_meta", {})
            if not isinstance(meta, dict):
                raise RpcError(-32602, "Invalid tool call metadata", request_id)
            approval_id = meta.get("sentinelApprovalId")
            if approval_id is not None:
                try:
                    if not isinstance(approval_id, str) or str(UUID(approval_id)) != approval_id:
                        raise ValueError("Invalid approval ID")
                except ValueError as error:
                    raise RpcError(-32602, "Invalid approval ID", request_id) from error
            decision = await admit(
                request,
                request_id,
                name,
                arguments,
                request.headers.get("mcp-session-id"),
                approval_id,
            )
            payload = decision.get("payload")
            if payload is None:
                payload = {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": decision.get("execution_reason", decision["reason"]),
                        }
                    ],
                }
            metadata = {
                "sentinelCallId": decision["call_id"],
                "sentinelDecision": decision["decision"],
            }
            if decision.get("contained"):
                metadata["sentinelContained"] = True
            if decision["approval_id"]:
                metadata["sentinelApprovalId"] = decision["approval_id"]
            if "execution_status" in decision:
                metadata["sentinelExecutionStatus"] = decision["execution_status"]
                metadata["sentinelResponseStatus"] = decision["response_status"]
            payload["_meta"] = metadata
            return JSONResponse(result(request_id, payload))
        raise RpcError(-32601, "Method not found", request_id)
    except RpcError as error:
        return JSONResponse(error_response(error))


@router.get("/mcp")
async def get(request: Request):
    request.app.state.rate_guard.ingress()
    agent, credential = _identity(request)
    _session(request, agent, credential)
    # Standalone SSE streams are optional. This service returns JSON on POST only.
    return Response(status_code=405, headers={"Allow": "POST, DELETE"})


@router.delete("/mcp")
async def delete(request: Request):
    request.app.state.rate_guard.ingress()
    agent, credential = _identity(request)
    _session(request, agent, credential)
    request.app.state.mcp_sessions.close(request.headers["mcp-session-id"])
    return Response(status_code=204)
