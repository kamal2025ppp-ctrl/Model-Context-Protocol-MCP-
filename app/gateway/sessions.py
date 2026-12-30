"""Bounded single-process MCP session registry, bound to the current credential."""

from dataclasses import dataclass
from time import monotonic

from app.authentication.errors import AuthError
from app.authentication.tokens import new_token, token_hash

SESSION_TTL = 1800
MAX_SESSIONS = 128


@dataclass
class Session:
    agent_id: int
    credential_digest: str
    deadline: float
    initialized: bool = False


class SessionRegistry:
    def __init__(self):
        self.sessions: dict[str, Session] = {}

    def _prune(self):
        now = monotonic()
        for key in list(self.sessions):
            if self.sessions[key].deadline <= now:
                del self.sessions[key]

    def create(self, agent_id: int, credential: str) -> str:
        self._prune()
        if len(self.sessions) >= MAX_SESSIONS:
            raise AuthError(503, "SESSION_LIMIT")
        session_id = new_token()
        self.sessions[session_id] = Session(
            agent_id, token_hash(credential), monotonic() + SESSION_TTL
        )
        return session_id

    def require(self, session_id: str | None, agent_id: int, credential: str) -> Session:
        self._prune()
        if not session_id:
            raise AuthError(400, "SESSION_REQUIRED")
        session = self.sessions.get(session_id)
        if (
            session is None
            or session.agent_id != agent_id
            or session.credential_digest != token_hash(credential)
        ):
            raise AuthError(404, "SESSION_INVALID")
        return session

    def revoke_agent(self, agent_id: int):
        for key, session in list(self.sessions.items()):
            if session.agent_id == agent_id:
                self.close(key)

    def close(self, session_id: str):
        self.sessions.pop(session_id, None)
