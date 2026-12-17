import json
import sys
from pathlib import Path

import pytest

from app.config.independent_profile import PROFILE_KEY, add_profile
from app.config.server_profiles import load_profiles


def test_add_preserves_existing_profiles(tmp_path):
    demo = tmp_path / "demo"
    demo.mkdir()
    (demo / ".sentinel-demo.json").write_text('{"format":"sentinel-demo-v1"}', encoding="utf-8")
    script = tmp_path / "existing.py"
    script.touch()
    original = {"demo_lab": {"executable": sys.executable, "script": str(script)}}
    catalog = demo / "profiles.json"
    catalog.write_text(json.dumps(original), encoding="utf-8")
    tool_root = tmp_path / "independent"
    tool_root.mkdir()
    (tool_root / "server.py").touch()
    assert add_profile(demo, tool_root, Path(sys.executable)) == catalog
    result = json.loads(catalog.read_text(encoding="utf-8"))
    assert result["demo_lab"] == original["demo_lab"]
    assert set(load_profiles(catalog)) == {"demo_lab", PROFILE_KEY}
    assert add_profile(demo, tool_root, Path(sys.executable)) == catalog
    other = tmp_path / "other"
    other.mkdir()
    (other / "server.py").touch()
    with pytest.raises(ValueError, match="differs"):
        add_profile(demo, other, Path(sys.executable))
    assert json.loads(catalog.read_text(encoding="utf-8")) == result
