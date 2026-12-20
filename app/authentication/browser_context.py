"""Select independent browser cookie pairs without storing tokens in JavaScript."""

import re

from fastapi import Request

from app.authentication.errors import AuthError

CONTEXT_HEADER = "x-sentinel-context"
CONTEXT_PATTERN = re.compile(r"[a-f0-9]{32}")
SESSION_COOKIE = "sentinel_session"
CSRF_COOKIE = "sentinel_csrf"


def browser_context(request: Request) -> str | None:
    values = request.headers.getlist(CONTEXT_HEADER)
    if not values:
        return None  # Existing non-dashboard HTTP clients.
    if len(values) != 1 or CONTEXT_PATTERN.fullmatch(values[0]) is None:
        raise AuthError(400, "SESSION_CONTEXT_INVALID")
    return values[0]


def cookie_name(request: Request, name: str) -> str:
    context = browser_context(request)
    return f"{name}_{context}" if context is not None else name


def session_cookie(request: Request) -> str | None:
    return request.cookies.get(cookie_name(request, SESSION_COOKIE))


def csrf_cookie(request: Request) -> str | None:
    return request.cookies.get(cookie_name(request, CSRF_COOKIE))
