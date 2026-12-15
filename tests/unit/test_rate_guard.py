"""Sliding window limits do not retain unbounded identity state."""

import pytest

from app.authentication.errors import AuthError
from app.gateway import rate_guard


def test_rate_windows(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(rate_guard, "monotonic", lambda: clock[0])
    guard = rate_guard.RateGuard(total=3, per_agent=2, window=60)
    for identifier in (1, 1, 2):
        guard.ingress()
        guard.agent(identifier)
    with pytest.raises(AuthError, match="GATEWAY_RATE_LIMITED"):
        guard.ingress()
    with pytest.raises(AuthError, match="GATEWAY_RATE_LIMITED"):
        guard.agent(1)
    assert guard.sample_denial()
    assert not guard.sample_denial()
    clock[0] = 60.0
    guard.ingress()
    guard.agent(3)
    assert dict(guard.counts) == {3: 1}
    assert guard.sample_denial()
