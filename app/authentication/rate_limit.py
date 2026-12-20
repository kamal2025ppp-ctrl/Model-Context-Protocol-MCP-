"""Bounded, per-process login throttling for the single-worker local prototype."""

from collections import deque
from threading import Lock
from time import monotonic

from app.authentication.bootstrap import normalize_username
from app.authentication.errors import AuthError


class LoginLimiter:
    def __init__(
        self, per_ip: int = 10, total: int = 60, window: float = 60, per_account: int = 10
    ):
        self.per_ip = per_ip
        self.total = total
        self.per_account = per_account
        self.window = window
        self.attempts: deque[tuple[float, str, str]] = deque()
        self.lock = Lock()

    def check(self, address: str, username: str = "") -> None:
        account = normalize_username(username)
        with self.lock:
            now = monotonic()
            while self.attempts and self.attempts[0][0] <= now - self.window:
                self.attempts.popleft()
            count = sum(ip == address for _, ip, _ in self.attempts)
            account_count = sum(name == account for _, _, name in self.attempts)
            if (
                count >= self.per_ip
                or len(self.attempts) >= self.total
                or (account and account_count >= self.per_account)
            ):
                raise AuthError(429, "LOGIN_RATE_LIMITED")
            self.attempts.append((now, address, account))
