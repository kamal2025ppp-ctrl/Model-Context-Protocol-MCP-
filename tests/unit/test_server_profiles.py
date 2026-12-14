"""Fail-closed validation of offline profile configuration."""

import json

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
