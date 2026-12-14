"""Consistent SQLite snapshots and isolated restore; never overwrite live state."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from app.database.integrity import check_integrity


def _copy_database(source: str | Path, destination: str | Path) -> Path:
    src = Path(source).resolve(strict=True)
    dst = Path(destination).resolve()
    if not src.is_file():
        raise ValueError("Source must be a database file")
    if src == dst:
        raise ValueError("Source and destination must differ")
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation avoids replacing an existing snapshot or production DB.
    fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        with (
            closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as original,
            closing(sqlite3.connect(dst)) as copy,
        ):
            check_integrity(original)
            original.backup(copy)
            check_integrity(copy)
            copy.execute("PRAGMA journal_mode = DELETE")
        return dst
    except BaseException:
        dst.unlink(missing_ok=True)
        raise


def backup(source: str | Path, destination: str | Path) -> Path:
    """Capture a consistent snapshot, including committed WAL data."""
    return _copy_database(source, destination)


def restore_to_new_database(source: str | Path, destination: str | Path) -> Path:
    """Validate and restore into a new path for offline inspection."""
    return _copy_database(source, destination)
