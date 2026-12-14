"""Local database maintenance CLI; no network access."""

import argparse
from contextlib import closing
from pathlib import Path

from app.database.backup import backup, restore_to_new_database
from app.database.connection import connect
from app.database.initializer import initialize
from app.database.integrity import check_integrity
from app.maintenance.restore import restore_safe


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP Sentinel SQLite maintenance")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "check"):
        command = sub.add_parser(name)
        command.add_argument("database", type=Path)
    for name in ("backup", "restore", "restore-safe"):
        command = sub.add_parser(name)
        command.add_argument("source", type=Path)
        command.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "init":
        versions = initialize(args.database)
        print(f"Database initialized; new migrations: {versions}")
    elif args.command == "check":
        with closing(connect(args.database.resolve(strict=True))) as db:
            check_integrity(db)
        print("Integrity checks passed")
    elif args.command == "backup":
        print(backup(args.source, args.destination))
    elif args.command == "restore-safe":
        print(restore_safe(args.source, args.destination))
    else:
        print(restore_to_new_database(args.source, args.destination))


if __name__ == "__main__":
    main()
