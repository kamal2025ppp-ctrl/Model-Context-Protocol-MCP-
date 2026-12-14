"""OPA error handling must not grant access."""

import subprocess

import pytest

from app.authentication.errors import AuthError
from app.policy_engine.opa import OpaEngine, trusted_source


@pytest.mark.parametrize(
    "output", ["{}", '{"result":[]}', '{"result":[{"expressions":[{"value":"OTHER"}]}]}']
)
def test_bad_opa_output_denied(monkeypatch, output):
    engine = OpaEngine()
    engine.executable = "fixture"
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, output, "")
    )
    with pytest.raises(AuthError, match="POLICY_UNAVAILABLE"):
        engine.evaluate(trusted_source(), {}, "decision")


def test_untrusted_rego_rejected():
    engine = OpaEngine()
    engine.executable = "fixture"
    with pytest.raises(AuthError, match="POLICY_UNAVAILABLE"):
        engine.evaluate("package arbitrary", {}, "decision")


def test_opa_timeout(monkeypatch):
    engine = OpaEngine()
    engine.executable = "fixture"

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("opa", 2)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(AuthError, match="POLICY_UNAVAILABLE"):
        engine.evaluate(trusted_source(), {}, "decision")
