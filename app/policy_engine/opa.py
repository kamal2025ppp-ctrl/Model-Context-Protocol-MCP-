"""Evaluate an exact trusted Rego module with the local OPA CLI."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.authentication.errors import AuthError
from app.discovery.definitions import canonical_json

SOURCE_PATH = Path(__file__).resolve().parents[2] / "policies" / "access.rego"
EFFECTS = {"ALLOW", "DENY", "REQUIRE_APPROVAL"}
TIMEOUT = 2


def trusted_source() -> str:
    return SOURCE_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")


class OpaEngine:
    def __init__(self, executable: str | None = None):
        configured = executable or os.environ.get("MCP_SENTINEL_OPA_EXECUTABLE") or "opa"
        found = shutil.which(configured)
        self.executable = str(Path(found).resolve()) if found else None

    def evaluate(self, source: str, payload: dict, query: str):
        try:
            if (
                self.executable is None
                or source != trusted_source()
                or query not in {"decision", "visible"}
            ):
                raise AuthError(503, "POLICY_UNAVAILABLE")
            with tempfile.TemporaryDirectory(prefix="sentinel-opa-") as directory:
                policy = Path(directory) / "access.rego"
                policy.write_text(source, encoding="utf-8", newline="\n")
                completed = subprocess.run(
                    [
                        self.executable,
                        "eval",
                        "--format=json",
                        "--strict-builtin-errors",
                        "--stdin-input",
                        "--data",
                        str(policy),
                        "data.sentinel." + query,
                    ],
                    input=canonical_json(payload),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=TIMEOUT,
                    check=True,
                )
            if len(completed.stdout) > 65536:
                raise ValueError("OPA result too large")
            data = json.loads(completed.stdout)
            results = data["result"]
            if len(results) != 1 or len(results[0]["expressions"]) != 1:
                raise ValueError("Ambiguous OPA result")
            value = results[0]["expressions"][0]["value"]
            if query == "decision":
                if not isinstance(value, str) or value not in EFFECTS:
                    raise ValueError("Invalid policy decision")
            elif (
                not isinstance(value, list)
                or len(value) > 64
                or any(not isinstance(item, str) for item in value)
            ):
                raise ValueError("Invalid visibility result")
            return value
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
        ) as error:
            raise AuthError(503, "POLICY_UNAVAILABLE") from error


def verify_engine(engine, source: str) -> None:
    target = {
        "agent_id": 1,
        "tool_name": "synthetic.test",
        "definition_hash": "a" * 64,
        "action": "read",
        "resource": "F001",
    }
    for effects, expected in (
        ([], "DENY"),
        (["ALLOW"], "ALLOW"),
        (["ALLOW", "REQUIRE_APPROVAL"], "REQUIRE_APPROVAL"),
        (["ALLOW", "REQUIRE_APPROVAL", "DENY"], "DENY"),
    ):
        rules = [{**target, "effect": effect} for effect in effects]
        if engine.evaluate(source, {**target, "rules": rules}, "decision") != expected:
            raise AuthError(503, "POLICY_SELF_TEST_FAILED")
