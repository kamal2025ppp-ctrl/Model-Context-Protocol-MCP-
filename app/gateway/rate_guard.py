"""Bound ingress rate and sample rejected authentication attempts without secrets."""

from collections import Counter, deque
from time import monotonic

from app.authentication.errors import AuthError


class RateGuard:
    def __init__(self, total=6000, per_agent=3000, window=60):
        self.total = total
        self.per_agent = per_agent
        self.window = window
        self.incoming = deque()
        self.accepted = deque()
        self.counts = Counter()
        self.last_denial = float("-inf")

    def ingress(self):
        now = monotonic()
        while self.incoming and self.incoming[0] <= now - self.window:
            self.incoming.popleft()
        if len(self.incoming) >= self.total:
            raise AuthError(429, "GATEWAY_RATE_LIMITED")
        self.incoming.append(now)

    def agent(self, identifier):
        now = monotonic()
        while self.accepted and self.accepted[0][0] <= now - self.window:
            _, old = self.accepted.popleft()
            self.counts[old] -= 1
            if self.counts[old] == 0:
                del self.counts[old]
        if self.counts[identifier] >= self.per_agent or len(self.accepted) >= self.total:
            raise AuthError(429, "GATEWAY_RATE_LIMITED")
        self.accepted.append((now, identifier))
        self.counts[identifier] += 1

    def sample_denial(self):
        now = monotonic()
        if now - self.last_denial < 10:
            return False
        self.last_denial = now
        return True
