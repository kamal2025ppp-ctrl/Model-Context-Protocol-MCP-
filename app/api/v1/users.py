"""Administrative user and session management."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.authentication.errors import AuthError
from app.authentication.passwords import hash_password
from app.authorization.permissions import authorized_session
from app.schemas.users import CreateUser, RoleCode, UpdateUser, UserSort, UserStatus
from app.services import users

router = APIRouter(prefix="/users", tags=["Users"])
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("")
def list_users(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: RoleCode | None = None,
    active: bool | None = None,
    sort: UserSort = UserSort.ID_DESC,
) -> dict:
    with authorized_session(request, "users.manage") as (db, _):
        return users.list_users(
            db, offset=offset, limit=limit, search=search, role=role, active=active, sort=sort
        )


@router.post("", status_code=201)
def create_user(body: CreateUser, request: Request) -> dict:
    # Do not perform expensive password work for an unauthorized requester.
    with authorized_session(request, "users.manage", write=True):
        users.normalized_identity(body.username, body.display_name)
    try:
        encoded = hash_password(body.password)
    except (ValueError, UnicodeError) as error:
        raise AuthError(422, "PASSWORD_INVALID") from error
    # Revalidate identity, authorization and CSRF after password hashing.
    with authorized_session(request, "users.manage", write=True) as (db, actor):
        return users.create_user(
            db, actor["user_id"], body.username, body.display_name, encoded, body.role
        )


@router.get("/{user_id}")
def get_user(user_id: int, request: Request) -> dict:
    with authorized_session(request, "users.manage") as (db, _):
        return users.get_user(db, user_id)


@router.patch("/{user_id}")
def update_user(user_id: int, body: UpdateUser, request: Request) -> dict:
    with authorized_session(request, "users.manage", write=True) as (db, actor):
        return users.update_user(db, actor["user_id"], user_id, body.model_dump(exclude_unset=True))


@router.patch("/{user_id}/status")
def set_status(user_id: int, body: UserStatus, request: Request) -> dict:
    with authorized_session(request, "users.manage", write=True) as (db, actor):
        return users.set_status(db, actor["user_id"], user_id, body.is_active)


@router.get("/{user_id}/sessions")
def list_sessions(user_id: int, request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    with authorized_session(request, "sessions.revoke") as (db, actor):
        return users.list_sessions(db, user_id, actor["session_id"], offset, limit)


@router.post("/{user_id}/sessions/revoke")
def revoke_sessions(user_id: int, request: Request) -> dict:
    with authorized_session(request, "sessions.revoke", write=True) as (db, actor):
        return {"revoked": users.revoke_all(db, actor["user_id"], user_id)}
