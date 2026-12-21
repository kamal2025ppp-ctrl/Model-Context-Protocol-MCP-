"""Transactional audit fingerprints and independent, bounded chain verification."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager

MAX_ENTRIES = 200_000
ZERO = "0" * 64
ROW_FIELDS = (
    "id",
    "user_id",
    "agent_id",
    "call_id",
    "event_code",
    "object_ref",
    "outcome",
    "details_json",
    "created_at",
)
REQUIRED_TRIGGERS = {
    "audit_chain_append_entry",
    "audit_chain_no_update",
    "audit_chain_no_delete",
    "audit_log_insert_chain",
    "audit_log_update_chain",
    "audit_log_delete_chain",
    "audit_log_protect_update",
    "audit_log_protect_delete",
}


# Catalog SQL is fixed by migrations 006 and 011, normalized by the migration runner.
SCHEMA_NAMES = sorted(
    REQUIRED_TRIGGERS
    | {"audit_chain", "audit_chain_append", "audit_logs", "ix_audit_chain_audit_id_seq"}
)
SCHEMA_HASH = "2a327f15ade9c3994b9a6714e7479876f472c323c183c68a238178fc3c3c3828"


def digest(*values):
    data = json.dumps(values, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


class AuditConnection(sqlite3.Connection):
    audit_mutation = ""


@contextmanager
def allow_audit_mutation(db, mode):
    """Only the defined correction and backed-up retention paths need this scope."""
    if mode not in {"correction", "retention"} or not db.in_transaction or db.audit_mutation:
        raise RuntimeError("Invalid audit mutation scope")
    db.audit_mutation = mode
    try:
        yield
    finally:
        db.audit_mutation = ""


def _result(status, checked=0, **extra):
    return {"status": status, "checked_entries": checked, **extra}


def verify(db, *, checkpoint=None):
    """Use a consistent read snapshot; no raw audit contents leave this function."""
    checked = 0
    try:
        schema = dict(db.execute("SELECT name,sql FROM sqlite_schema"))
        if (
            not all(schema.get(name) for name in SCHEMA_NAMES)
            or digest("schema-v1", [(name, schema[name]) for name in SCHEMA_NAMES]) != SCHEMA_HASH
        ):
            return _result("INVALID", reason="AUDIT_SCHEMA_CHANGED")
        state = {}
        previous = ZERO
        checkpoint_seen = checkpoint is None
        genesis = None
        for seq, identifier, operation, row_hash, prev, chain_hash in db.execute(
            "SELECT seq,audit_id,operation,row_hash,previous_hash,chain_hash "
            "FROM audit_chain ORDER BY seq"
        ):
            if checked >= MAX_ENTRIES:
                return _result("LIMIT", checked)
            if (
                seq != checked + 1
                or prev != previous
                or chain_hash != digest("chain-v1", seq, identifier, operation, row_hash, prev)
            ):
                return _result("INVALID", checked, reason="AUDIT_CHAIN_CHANGED")
            if seq == 1:
                if operation != "GENESIS" or identifier != 0:
                    return _result("INVALID", checked, reason="AUDIT_CHAIN_CHANGED")
                genesis = chain_hash
            elif operation == "INSERT" and identifier not in state:
                state[identifier] = row_hash
            elif operation == "UPDATE" and identifier in state:
                state[identifier] = row_hash
            elif operation == "DELETE" and state.get(identifier) == row_hash:
                del state[identifier]
            else:
                return _result("INVALID", checked, reason="AUDIT_CHAIN_CHANGED")
            if checkpoint and seq == checkpoint["seq"]:
                checkpoint_seen = (
                    chain_hash == checkpoint["chain_hash"] and genesis == checkpoint["genesis"]
                )
            previous = chain_hash
            checked += 1
        if not checked or not checkpoint_seen:
            return _result("INVALID", checked, reason="AUDIT_CHAIN_CHANGED")
        for row in db.execute("SELECT " + ",".join(ROW_FIELDS) + " FROM audit_logs"):
            if state.pop(row[0], None) != digest("row-v1", *row):
                return _result("INVALID", checked, reason="AUDIT_ROW_CHANGED")
        if state:
            return _result("INVALID", checked, reason="AUDIT_ROW_CHANGED")
        return _result(
            "VALID", checked, genesis=genesis, tip=previous, anchored=checkpoint is not None
        )
    except sqlite3.Error:
        return _result("UNAVAILABLE", checked)
