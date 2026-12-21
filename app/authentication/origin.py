"""Exact origin validation with a narrowly scoped Codespaces browser fallback."""

from fastapi import Request

from app.authentication.errors import AuthError


def require_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    expected = request.app.state.origin
    if origin == expected and len(request.headers.getlist("origin")) == 1:
        return

    # GitHub's forwarding proxy may rewrite a same-origin browser request's
    # Origin to loopback while preserving Referer and browser Fetch Metadata.
    # This exception applies only in explicitly enabled private demo mode.
    # Do not trust arbitrary forwarded-host headers, null or missing origins.
    if (
        getattr(request.app.state, "codespace_demo", False)
        and origin in {"http://localhost:8000", "http://127.0.0.1:8000"}
        and request.headers.get("sec-fetch-site") == "same-origin"
        and request.headers.get("referer", "").startswith(expected + "/")
        and len(request.headers.getlist("origin")) == 1
        and len(request.headers.getlist("referer")) == 1
        and len(request.headers.getlist("sec-fetch-site")) == 1
    ):
        return

    raise AuthError(403, "ORIGIN_INVALID")
