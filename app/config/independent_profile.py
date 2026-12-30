"""Explicit operator-only setup for the existing isolated demo profile catalog."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from app.config.server_profiles import load_profiles

PROFILE_KEY = "independent_tools"


def add_profile(directory: Path, tool_root: Path, executable: Path) -> Path:
    directory = directory.resolve(strict=True)
    marker = directory / ".sentinel-demo.json"
    if json.loads(marker.read_text(encoding="utf-8")) not in (
        {"format": "sentinel-demo-v1"},
        {"format": "sentinel-protected-v1"},
    ):
        raise ValueError("Only a completed isolated demo is supported")
    catalog = directory / "profiles.json"
    if catalog.is_symlink() or not catalog.is_file():
        raise ValueError("Expected a local profile catalog")
    load_profiles(catalog)
    raw = json.loads(catalog.read_text(encoding="utf-8"))
    script = tool_root.resolve(strict=True) / "server.py"
    executable = executable.absolute()
    if not script.is_file() or not executable.is_file():
        raise ValueError("Install the independent server and its virtual environment first")
    entry = {"executable": str(executable), "script": str(script)}
    if PROFILE_KEY in raw:
        if raw[PROFILE_KEY] != entry:
            raise ValueError("Existing independent profile differs; review it manually")
        return catalog
    raw[PROFILE_KEY] = entry
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(raw, handle, indent=2)
            handle.write("\n")
        load_profiles(temporary)
        os.replace(temporary, catalog)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--tool-root", required=True, type=Path)
    parser.add_argument("--python", required=True, type=Path)
    args = parser.parse_args()
    catalog = add_profile(args.directory, args.tool_root, args.python)
    print(f"Approved local profile key: {PROFILE_KEY}")
    print(f"Catalog: {catalog}")
    print("Restart Sentinel, then register and discover using the authorized UI roles.")


if __name__ == "__main__":
    main()
