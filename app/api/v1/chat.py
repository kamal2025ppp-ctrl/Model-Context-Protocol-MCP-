"""Owner-scoped chat for the isolated demo, using the same MCP transport and policies."""

from fastapi import APIRouter, Request

from app.authentication.errors import AuthError
from app.authorization.permissions import authorized_session
from app.gateway import transport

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
