"""Offline, interactive bootstrap of the first system administrator."""

import argparse
import getpass
import re
from pathlib import Path

from app.audit.auth import record_auth
from app.authentication.passwords import hash_password
from app.authentication.tokens import timestamp
from app.database.initializer import initialize
from app.database.manager import Database

USERNAME = re.compile(r"[a-z][a-z0-9_.-]{2,63}")


def normalize_username(value: str) -> str:
    return value.strip().lower()


def bootstrap_admin(database: Database, username: str, display_name: str, password: str) -> int:
    username = normalize_username(username)
    display_name = display_name.strip()
    if not USERNAME.fullmatch(username) or not 1 <= len(display_name) <= 100:
        raise ValueError("Invalid username or display name")
    encoded = hash_password(password)
    with database.session(write=True) as db:
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise RuntimeError("Initial administrator bootstrap is already closed")
        role = db.execute("SELECT id FROM roles WHERE code='SYSTEM_ADMIN'").fetchone()
        if role is None:
            raise RuntimeError("Database is not initialized")
        user_id = db.execute(
            """INSERT INTO users
            (role_id, username, display_name, password_hash, is_active, created_at)
            VALUES (?, ?, ?, ?, 1, ?)""",
            (role[0], username, display_name, encoded, timestamp()),
        ).lastrowid
        record_auth(db, "ADMIN_BOOTSTRAP", "SUCCESS", user_id)
        return user_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the first administrator offline")
    parser.add_argument("database", type=Path)
    parser.add_argument("--username", required=True)
    parser.add_argument("--display-name", required=True)
    args = parser.parse_args()
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match")
    initialize(args.database)
    try:
        bootstrap_admin(Database(args.database), args.username, args.display_name, password)
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))
    print("Initial administrator created")


if __name__ == "__main__":
    main()
