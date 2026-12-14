"""Administrative MCP agent registration and credentials."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.authorization.permissions import authorized_session
from app.schemas.registry import AgentCreate, AgentStatus, AgentUpdate
from app.services import agents

router = APIRouter(prefix="/agents", tags=["MCP agents"])
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("")
def list_agents(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> dict:
    with authorized_session(request, "agents.manage") as (db, _):
        return agents.list_agents(db, offset, limit, search)


@router.post("", status_code=201)
def create(body: AgentCreate, request: Request) -> dict:
    with authorized_session(request, "agents.manage", write=True) as (db, actor):
        return agents.create_agent(db, actor["user_id"], body.name, body.owner_id)


@router.get("/{agent_id}")
def detail(agent_id: int, request: Request) -> dict:
    with authorized_session(request, "agents.manage") as (db, _):
        return agents.get_agent(db, agent_id)


@router.patch("/{agent_id}")
def update(agent_id: int, body: AgentUpdate, request: Request) -> dict:
    with authorized_session(request, "agents.manage", write=True) as (db, actor):
        return agents.update_agent(
            db, actor["user_id"], agent_id, body.model_dump(exclude_unset=True)
        )


@router.patch("/{agent_id}/status")
def status(agent_id: int, body: AgentStatus, request: Request) -> dict:
    with authorized_session(request, "agents.manage", write=True) as (db, actor):
        return agents.set_status(db, actor["user_id"], agent_id, body.is_active)


@router.post("/{agent_id}/credentials")
def credentials(agent_id: int, request: Request) -> dict:
    with authorized_session(request, "agents.manage", write=True) as (db, actor):
        return agents.issue(db, actor["user_id"], agent_id)


@router.post("/{agent_id}/credentials/revoke")
def revoke(agent_id: int, request: Request) -> dict:
    with authorized_session(request, "agents.manage", write=True) as (db, actor):
        return agents.revoke(db, actor["user_id"], agent_id)


@router.get("/{agent_id}/activity")
def activity(agent_id: int, request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    with authorized_session(request, "agents.manage") as (db, _):
        return agents.activity(db, agent_id, offset, limit)
