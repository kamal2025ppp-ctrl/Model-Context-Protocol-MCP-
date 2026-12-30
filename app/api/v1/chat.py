"""Owner-scoped chat for the isolated demo, using the same MCP transport and policies."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ai_agent.contracts import AgentError, decode
from ai_agent.dlp import DLPError, dlp_guard
from ai_agent.engine import catalog
from ai_agent.instructions import matches_demo_request, requested_operation
from ai_agent.ollama import OllamaPlanner
from app.approvals import store as approvals
from app.authentication.browser_context import csrf_cookie
from app.authentication.errors import AuthError
from app.authentication.passwords import verify_password
from app.authorization.permissions import authorized_session
from app.gateway import transport
from app.gateway.identity import gateway_agent, gateway_credential
from app.gateway.visibility import visible_tools
from app.mcp_adapter.stdio_pool import PROTOCOL
from app.security import model_dlp
from app.services.agents import AVAILABLE

router = APIRouter(prefix="/chat", tags=["Demo chat"])


@router.get("/agents")
def agents(request: Request):
    with authorized_session(request, "agents.manage") as (db, actor):
        rows = db.execute(
            f"""SELECT id,name FROM agents a WHERE owner_id=? AND {AVAILABLE}
            ORDER BY name,id""",
            (actor["user_id"],),
        )
        return {"items": [dict(row) for row in rows]}


@router.post("/{agent_id}/mcp")
@router.delete("/{agent_id}/mcp")
async def chat(request: Request, agent_id: int):
    if not 0 < agent_id < 2**63:
        raise AuthError(404, "CHAT_AGENT_UNAVAILABLE")
    request.state.dashboard_agent = agent_id
    if request.method == "DELETE":
        return await transport.delete(request)
    return await transport.post(request)


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=1, max_length=1000)


def _require_chat_session(db, request):
    agent = gateway_agent(db, request)
    if request.headers.get("mcp-protocol-version") != PROTOCOL:
        raise AuthError(400, "PROTOCOL_VERSION_INVALID")
    session = request.app.state.mcp_sessions.require(
        request.headers.get("mcp-session-id"), agent["id"], gateway_credential(request)
    )
    if not session.initialized:
        raise AuthError(403, "SESSION_NOT_INITIALIZED")
    return agent


def require_chat_session(request):
    with request.app.state.auth.database.session() as db:
        return _require_chat_session(db, request)


class ApprovalPoll(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[UUID] = Field(min_length=1, max_length=approvals.MAX_PENDING_PER_AGENT)


@router.post("/{agent_id}/approval-status")
async def approval_status(request: Request, agent_id: int, body: ApprovalPoll):
    """Read statuses only; no review information, arguments or execution privileges."""
    if not 0 < agent_id < 2**63:
        raise AuthError(404, "CHAT_AGENT_UNAVAILABLE")
    request.state.dashboard_agent = agent_id
    state = request.app.state
    state.rate_guard.ingress()
    with state.auth.database.session() as db:
        agent = _require_chat_session(db, request)
        state.rate_guard.agent(agent["id"])
        return {
            "statuses": approvals.requester_statuses(
                db, agent["id"], request.state.dashboard_session_id, [str(i) for i in body.ids]
            )
        }


@router.post("/{agent_id}/plan")
async def plan(request: Request, agent_id: int, body: Prompt):
    """Return an untrusted proposal. Tool dispatch is always a separate MCP request."""
    if not 0 < agent_id < 2**63:
        raise AuthError(404, "CHAT_AGENT_UNAVAILABLE")
    request.state.dashboard_agent = agent_id
    state = request.app.state
    state.rate_guard.ingress()
    agent = require_chat_session(request)
    state.rate_guard.agent(agent["id"])
    protected = (
        gateway_credential(request),
        csrf_cookie(request),
        request.headers.get("mcp-session-id"),
    )
    local_protected = (*protected, request.headers.get("x-sentinel-context"))

    def check(value, *, output=False):
        with state.auth.database.session() as db:
            _require_chat_session(db, request)
            if not output:
                delay = model_dlp.retry_after(db, agent["owner_id"])
                if delay:
                    raise AuthError(429, "MODEL_COOLDOWN", retry_after=delay)
            usernames = model_dlp.registered_usernames(db)
            dlp_guard(value, local_protected, usernames=usernames, output=output)

    user_input = True
    try:
        # Refuse sensitive prompts before tool discovery, even if inference is disabled.
        check(body.prompt)
        if not state.ollama_enabled:
            raise AuthError(503, "OLLAMA_DISABLED")
        if state.ollama_lock.locked():
            raise AuthError(429, "OLLAMA_BUSY")
        async with state.ollama_lock:
            # A bare exact password of the signed-in account is also blocked. Check only
            # this one account, once per eligible request, under the single-inference lock.
            # No guessing substrings, scanning other accounts or persisting plaintext.
            if 12 <= len(body.prompt) <= 128 and len(body.prompt.encode("utf-8")) <= 512:
                with state.auth.database.session() as db:
                    _require_chat_session(db, request)
                    encoded = db.execute(
                        "SELECT password_hash FROM users WHERE id=?", (agent["owner_id"],)
                    ).fetchone()[0]
                if await asyncio.to_thread(verify_password, body.prompt, encoded):
                    raise DLPError("DLP_KNOWN_SECRET")
            user_input = False
            operation = requested_operation(body.prompt)
            tools = ()
            if operation:
                tools = tuple(
                    tool
                    for tool in catalog(await visible_tools(request))
                    if tool.name.rsplit(".", 1)[-1] == operation[0]
                )
                if len(tools) != 1:
                    raise AuthError(409, "CHAT_TOOL_UNAVAILABLE")

            # Recheck the actual user data + reviewed metadata after asynchronous discovery.
            # The complete account list stays inside this process, never in a model request.
            check(
                [
                    body.prompt,
                    [
                        {"name": tool.name, "description": tool.description, "schema": tool.schema}
                        for tool in tools
                    ],
                ]
            )
            reply = await OllamaPlanner().propose(body.prompt, tools, protected=protected)
            result = {"text": reply.text, "plan": None}
            if reply.call is not None:
                if len(tools) != 1 or tools[0].alias != reply.call.alias:
                    raise DLPError("MODEL_INTENT_MISMATCH", output=True)
                tool = tools[0]
                args = decode(reply.call.arguments)
                if not matches_demo_request(body.prompt, tool.name, args):
                    raise DLPError("MODEL_INTENT_MISMATCH", output=True)
                result = {"text": "", "plan": {"name": tool.name, "args": args}}
            check(result, output=True)
            return result
    except DLPError as error:
        with state.auth.database.session(write=True) as db:
            paused = model_dlp.record_block(db, agent, error, user_input=user_input)
        if paused:
            raise AuthError(429, "MODEL_COOLDOWN", retry_after=paused) from None
        # A generic rejection avoids exposing the precise matching rule to chat users.
        code = "DLP_RESPONSE_BLOCKED" if error.output else "DLP_BLOCKED"
        raise AuthError(422, code) from None
    except AgentError as error:
        raise AuthError(503, "OLLAMA_UNAVAILABLE") from error
