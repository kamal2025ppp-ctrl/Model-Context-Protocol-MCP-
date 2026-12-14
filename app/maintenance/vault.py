"""Operator-local backup vault; paths are never accepted from HTTP."""

import re
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.authentication.tokens import timestamp
from app.database.backup import backup

NAME = re.compile(r"snapshot-[0-9]{8}T[0-9]{9}Z-[0-9a-f]{32}\.sqlite3")


class BackupVault:
    def __init__(self, database_path):
        self.source = Path(database_path)
        self.directory = self.source.parent / (self.source.name + ".backups")
        self.lock = Lock()

    def _directory(self):
        if self.directory.is_symlink():
            raise RuntimeError("Backup directory cannot be a symlink")
        self.directory.mkdir(mode=0o700, exist_ok=True)
        if self.directory.resolve() != self.directory:
            raise RuntimeError("Invalid backup directory")
        return self.directory

    def list(self):
        directory = self._directory()
        files = [
            path
            for path in directory.iterdir()
            if NAME.fullmatch(path.name) and not path.is_symlink() and path.is_file()
        ]
        return [
            {"id": path.name, "size_bytes": path.stat().st_size}
            for path in sorted(files, reverse=True)
        ]

    def create(self):
        stamp = timestamp().replace("-", "").replace(":", "").replace(".", "")
        name = f"snapshot-{stamp}-{uuid4().hex}.sqlite3"
        path = backup(self.source, self._directory() / name)
        return {"id": path.name, "size_bytes": path.stat().st_size}

    def rotate(self, keep):
        removed = 0
        for item in self.list()[keep:]:
            path = self._directory() / item["id"]
            if not path.is_symlink() and path.is_file():
                path.unlink()
                removed += 1
        return removed
