"""Offline operator-approved stdio profiles; no launch commands from API callers."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}")


@dataclass(frozen=True)
class ServerProfile:
    executable: Path
    script: Path


def load_profiles(path: str | Path | None) -> dict[str, ServerProfile]:
    if path is None:
        return {}
    source = Path(path).resolve(strict=True)
    if source.stat().st_size > 65536:
        raise ValueError("Profile file too large")
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or len(raw) > 32:
        raise ValueError("Invalid profile catalog")
    result = {}
    for key, entry in raw.items():
        if not KEY.fullmatch(key) or not isinstance(entry, dict):
            raise ValueError("Invalid profile")
        if set(entry) != {"executable", "script"}:
            raise ValueError("Only executable and script are permitted")
        executable, script = Path(entry["executable"]), Path(entry["script"])
        if not executable.is_absolute() or not script.is_absolute():
            raise ValueError("Profiles require absolute paths")
        # Validate the target but preserve the invocation path. Resolving a venv's
        # Python symlink to the base interpreter loses its pyvenv.cfg and packages.
        executable.resolve(strict=True)
        script = script.resolve(strict=True)
        if not executable.is_file() or not script.is_file() or script.suffix.lower() != ".py":
            raise ValueError("Profile must point to an executable and Python script")
        result[key] = ServerProfile(executable, script)
    return result
