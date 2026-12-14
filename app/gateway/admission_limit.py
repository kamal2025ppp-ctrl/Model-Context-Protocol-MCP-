"""Bound active protocol requests in the single-worker prototype."""

from contextlib import contextmanager

from app.authentication.errors import AuthError


class AdmissionLimit:
    def __init__(self, maximum=16, per_agent=5):
        self.maximum = maximum
        self.per_agent = per_agent
        self.active = 0
        self.by_agent: dict[int, int] = {}

    @contextmanager
    def reserve(self, agent_id):
        count = self.by_agent.get(agent_id, 0)
        if self.active >= self.maximum or count >= self.per_agent:
            raise AuthError(429, "GATEWAY_BUSY")
        # No await occurs between checking and reserving in the event loop.
        self.active += 1
        self.by_agent[agent_id] = count + 1
        try:
            yield
        finally:
            self.active -= 1
            remaining = self.by_agent[agent_id] - 1
            if remaining:
                self.by_agent[agent_id] = remaining
            else:
                del self.by_agent[agent_id]
