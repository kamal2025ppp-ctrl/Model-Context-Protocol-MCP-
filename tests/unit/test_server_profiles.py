"""Fail-closed validation of offline profile configuration."""

import json
import subprocess
import sys
import venv

import pytest

from app.config.server_profiles import load_profiles


def test_default_empty_catalog():
    assert load_profiles(None) == {}


@pytest.mark.parametrize(
    "entry",
    [
        {"executable": "python", "script": "relative.py"},
        {"executable": "python", "script": "script.py", "args": ["--unsafe"]},
        {"url": "https://example.invalid/mcp"},
    ],
)
def test_profile_rejects_unapproved_shape(tmp_path, entry):
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"fixture": entry}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_profiles(path)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX venv symlink regression")
def test_preserves_venv_python_invocation(tmp_path):
    directory = tmp_path / "env"
    venv.EnvBuilder(with_pip=False, symlinks=True).create(directory)
    executable = directory / "bin" / "python"
    script = tmp_path / "fixture.py"
    script.write_text("import sys\nprint(sys.prefix)\n", encoding="utf-8")
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"fixture": {"executable": str(executable), "script": str(script)}}),
        encoding="utf-8",
    )
    profile = load_profiles(path)["fixture"]
    assert profile.executable == executable
    prefix = subprocess.check_output(
        [str(profile.executable), "-I", str(profile.script)], text=True, timeout=15
    ).strip()
    assert prefix == str(directory)
