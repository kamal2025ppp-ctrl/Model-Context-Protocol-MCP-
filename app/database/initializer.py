"""Explicit database bootstrap; no service or API is started."""

from contextlib import closing
from pathlib import Path

from app.database.connection import connect
from app.database.integrity import check_integrity
from app.database.migrations import DEFAULT_DIRECTORY, migrate
from app.database.seed import seed


def initialize(path: str | Path, directory: Path = DEFAULT_DIRECTORY) -> list[int]:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(target)) as db:
        applied = migrate(db, directory)
        seed(db)
        check_integrity(db)
    return applied
