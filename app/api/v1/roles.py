"""Fixed administrative roles and read-only permission catalog."""

from fastapi import APIRouter, Request

from app.authentication.errors import AuthError
from app.authorization.permissions import authorized_session

router = APIRouter(tags=["Roles and permissions"])


@router.get("/roles")
def roles(request: Request) -> dict:
    with authorized_session(request, "roles.read") as (db, _):
        return {"items": [dict(row) for row in db.execute("SELECT * FROM roles ORDER BY id")]}


@router.get("/permissions")
def permissions(request: Request) -> dict:
    with authorized_session(request, "roles.read") as (db, _):
        return {
            "items": [
                dict(row)
                for row in db.execute("SELECT id, code, description FROM permissions ORDER BY code")
            ]
        }


@router.get("/roles/{role_id}/permissions")
def role_permissions(role_id: int, request: Request) -> dict:
    with authorized_session(request, "roles.read") as (db, _):
        role = db.execute("SELECT * FROM roles WHERE id=?", (role_id,)).fetchone()
        if role is None:
            raise AuthError(404, "ROLE_NOT_FOUND")
        rows = db.execute(
            """SELECT p.id, p.code, p.description FROM permissions p
            JOIN role_permissions rp ON rp.permission_id=p.id
            WHERE rp.role_id=? ORDER BY p.code""",
            (role_id,),
        )
        return {"role": dict(role), "items": [dict(row) for row in rows]}
