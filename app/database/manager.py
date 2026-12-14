"""Connection lifecycle; no shared global connection or implicit commit."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import Connection

from app.database.connection import connect, transaction


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()

    @contextmanager
    def session(self, *, write: bool = False) -> Iterator[Connection]:
        with closing(connect(self.path)) as db, transaction(db, write=write):
            yield db
