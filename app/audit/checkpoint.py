"""Offline HMAC checkpoints. Keep the key and latest checkpoint on a separate host."""

import argparse
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from app.audit.integrity import verify


def write_new(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def read_key(path):
    with Path(path).open("rb") as file:
        key = file.read(33)
    if len(key) != 32:
        raise ValueError("Expected a 32-byte independent key")
    return key


def read_checkpoint(path, key):
    with Path(path).open("rb") as file:
        raw = file.read(2049)
    if len(raw) > 2048:
        raise ValueError("Invalid checkpoint")
    envelope = json.loads(raw)
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"version", "seq", "genesis", "chain_hash", "mac"}
        or type(envelope["version"]) is not int
        or envelope["version"] != 1
        or type(envelope["seq"]) is not int
        or envelope["seq"] < 1
    ):
        raise ValueError("Invalid checkpoint")
    for name in ("genesis", "chain_hash", "mac"):
        value = envelope[name]
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(char not in "0123456789abcdef" for char in value)
        ):
            raise ValueError("Invalid checkpoint")
    actual = envelope.pop("mac")
    if not hmac.compare_digest(actual, signature(envelope, key)):
        raise ValueError("Invalid checkpoint signature")
    return envelope


def signature(payload, key):
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


def inspect_database(path, checkpoint=None):
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        return verify(db, checkpoint=checkpoint)


def create_checkpoint(database, key, destination, previous=None):
    # Require explicit prior checkpoint when continuing a protected history.
    result = inspect_database(database, previous)
    if result["status"] != "VALID":
        raise ValueError("Audit verification failed")
    payload = {
        "version": 1,
        "seq": result["checked_entries"],
        "genesis": result["genesis"],
        "chain_hash": result["tip"],
    }
    envelope = {**payload, "mac": signature(payload, key)}
    write_new(destination, json.dumps(envelope, sort_keys=True).encode("ascii") + b"\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("keygen").add_argument("key", type=Path)
    for name in ("seal", "verify"):
        command = sub.add_parser(name)
        command.add_argument("database", type=Path)
        command.add_argument("key", type=Path)
        command.add_argument("checkpoint", type=Path)
        if name == "seal":
            previous = command.add_mutually_exclusive_group(required=True)
            previous.add_argument("--first", action="store_true")
            previous.add_argument("--previous", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "keygen":
            write_new(args.key, secrets.token_bytes(32))
            return
        key = read_key(args.key)
        if args.command == "seal":
            prior = read_checkpoint(args.previous, key) if args.previous else None
            result = create_checkpoint(args.database, key, args.checkpoint, prior)
        else:
            result = inspect_database(args.database, read_checkpoint(args.checkpoint, key))
        print(json.dumps(result))
        if result["status"] != "VALID":
            raise SystemExit(1)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Checkpoint operation failed ({type(error).__name__})\n")


if __name__ == "__main__":
    main()
