"""Owner-scoped chat for the isolated demo, using the same MCP transport and policies."""

from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ai_agent.contracts import AgentError, decode
from ai_agent.engine import catalog
from ai_agent.ollama import OllamaPlanner
from app.approvals import store as approvals
from app.authentication.browser_context import csrf_cookie
from app.authentication.errors import AuthError
from app.authorization.permissions import authorized_session
from app.gateway import transport
from app.gateway.identity import gateway_agent, gateway_credential
from app.gateway.visibility import visible_tools
from app.mcp_adapter.stdio_pool import PROTOCOL

router = APIRouter(prefix="/chat", tags=["Demo chat"])


@router.get("/agents")
def agents(request: Request):
    with authorized_session(request, "agents.manage") as (db, actor):
        rows = db.execute(
            """SELECT id,name FROM agents WHERE owner_id=? AND is_active=1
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
    if not state.ollama_enabled:
        raise AuthError(503, "OLLAMA_DISABLED")
    if state.ollama_lock.locked():
        raise AuthError(429, "OLLAMA_BUSY")
    async with state.ollama_lock:
        try:
            tools = catalog(await visible_tools(request))
            # Only send task + policy-filtered tool metadata. No tool results, cookies,
            # credentials, database records, audit logs or conversation history.
            protected = (
                gateway_credential(request),
                csrf_cookie(request),
                request.headers.get("mcp-session-id"),
            )
            reply = await OllamaPlanner().propose(body.prompt, tools, protected=protected)
            require_chat_session(request)
            if reply.call is None:
                return {"text": reply.text, "plan": None}
            tool = next(item for item in tools if item.alias == reply.call.alias)
            return {
                "text": "",
                "plan": {"name": tool.name, "args": decode(reply.call.arguments)},
            }
        except AgentError as error:
            raise AuthError(503, "OLLAMA_UNAVAILABLE") from error
