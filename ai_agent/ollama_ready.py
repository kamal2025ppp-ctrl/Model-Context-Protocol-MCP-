"""Bounded Windows startup probe using the same local-only model as the planner."""

import httpx

from ai_agent.contracts import MAX_JSON, AgentError, decode
from ai_agent.ollama import MODEL


def installed(*, transport=None):
    try:
        with httpx.Client(
            timeout=8, trust_env=False, follow_redirects=False, transport=transport
        ) as client:
            with client.stream("GET", "http://127.0.0.1:11434/api/tags") as response:
                if response.status_code != 200:
                    return False
                raw = bytearray()
                for chunk in response.iter_bytes():
                    if len(raw) + len(chunk) > MAX_JSON:
                        return False
                    raw.extend(chunk)
        data = decode(bytes(raw))
        entries = data.get("models") if isinstance(data, dict) else None
        return isinstance(entries, list) and any(
            isinstance(entry, dict) and entry.get("name") == MODEL for entry in entries
        )
    except (AgentError, httpx.HTTPError, ValueError, RecursionError):
        return False


if __name__ == "__main__":
    raise SystemExit(0 if installed() else 1)
