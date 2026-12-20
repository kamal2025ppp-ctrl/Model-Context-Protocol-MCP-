"""Reusable administrative permission checks inside the operation transaction."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Request

from app.authentication.browser_context import csrf_cookie, session_cookie
from app.authentication.errors import AuthError
from app.authentication.origin import require_origin
from app.authentication.service import AuthService
from app.database.seed import ROLE_PERMISSIONS


def require_permission(db: sqlite3.Connection, actor: sqlite3.Row, permission: str) -> None:
    # Fixed role ceiling: even a stray database grant cannot widen the approved matrix.
    if permission not in ROLE_PERMISSIONS.get(actor["role"], set()):
        raise AuthError(403, "PERMISSION_DENIED")
    grant = db.execute(
        """SELECT 1 FROM role_permissions rp JOIN permissions p ON p.id=rp.permission_id
        WHERE rp.role_id=? AND p.code=?""",
        (actor["role_id"], permission),
    ).fetchone()
    if grant is None:
        raise AuthError(403, "PERMISSION_DENIED")


@contextmanager
def authorized_session(
    request: Request, permission: str | tuple[str, ...], *, write: bool = False
) -> Iterator[tuple[sqlite3.Connection, sqlite3.Row]]:
    """Check identity, grant and (for writes) origin/CSRF in the same transaction."""
    if write:
        require_origin(request)
    auth: AuthService = request.app.state.auth
    with auth.database.session(write=write) as db:
        actor = auth.require_session(db, session_cookie(request))
        if write:
            auth.require_csrf(
                actor,
                csrf_cookie(request),
                request.headers.get("x-csrf-token"),
            )
        options = (permission,) if isinstance(permission, str) else permission
        for option in options:
            try:
                require_permission(db, actor, option)
                break
            except AuthError as error:
                if error.status != 403:
                    raise
        else:
            raise AuthError(403, "PERMISSION_DENIED")
        yield db, actor
