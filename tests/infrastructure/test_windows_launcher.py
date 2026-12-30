"""Check protected launcher pinning against the executable installed in Windows CI."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell only")
def test_pinned_opa(tmp_path):
    executable = shutil.which("opa.exe")
    if not executable and os.getenv("MCP_SENTINEL_REQUIRE_OPA") != "1":
        pytest.skip("Requires local OPA")
    assert executable
    script = Path(__file__).resolve().parents[2] / "scripts" / "resolve-opa.ps1"

    def resolve(target):
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script)],
            env={**os.environ, "MCP_SENTINEL_OPA_EXECUTABLE": str(target)},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    verified = resolve(executable)
    assert verified.returncode == 0, verified.stderr
    assert Path(verified.stdout.strip()).samefile(executable)
    invalid = tmp_path / "invalid.exe"
    invalid.write_bytes(b"not an executable")
    assert resolve(invalid).returncode != 0
