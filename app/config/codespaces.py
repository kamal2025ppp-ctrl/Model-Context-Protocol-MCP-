"""Explicit demo-only Codespaces origin; never derive trust from request headers."""

import os
import re

PORT = 8000
NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,60}[a-z0-9])?")
DOMAIN = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+")


def codespace_origin(port: int = PORT) -> str:
    name = os.environ.get("CODESPACE_NAME", "")
    domain = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "")
    if (
        os.environ.get("CODESPACES") != "true"
        or port != PORT
        or not NAME.fullmatch(name)
        or not DOMAIN.fullmatch(domain)
    ):
        raise ValueError("Expected a GitHub Codespaces environment and port 8000")
    return f"https://{name}-{port}.{domain}"
