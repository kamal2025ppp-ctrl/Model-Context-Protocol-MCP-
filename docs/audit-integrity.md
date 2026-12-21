# Phase 6 — tamper-evident audit records

Migration 011 preserves existing audit records and initializes an ordered SHA-256
chain. The genesis contains a random database identifier. Each entry links the
previous digest, sequence, operation, audit row ID and hash of the entire audit
row. Existing rows are baselined, not proof of their history before migration.
Every ordinary audit insert commits atomically with its fingerprint. Ordinary
updates/deletes and replacement are rejected. The existing approval failure
correction and backed-up retention operations have narrowly scoped mutation
permissions and append fingerprints to the chain. The ledger contains hashes
rather than copies of raw audit data. Historical hashes and IDs remain after
retention removes the underlying rows.

From Audit Logs select Verify integrity. The authenticated, CSRF-protected
POST /api/v1/audit/integrity checks the expected schema, sequence, links,
digests and all present audit rows against the journal in one snapshot. It
reports only status and count; an invalid check creates a HIGH security alert,
deduplicated while an incident remains open. It does not close or suspend
accounts. A failed verification never rewrites or repairs evidence. A valid
local result does not certify that an external checkpoint exists.

## Independent checkpoint workflow

SHA-256 alone cannot prevent a disk writer who recomputes a complete history or
rolls back to an internally consistent old backup. For stronger assurance run
the offline verifier on a trusted machine, retain the latest authenticated
checkpoint separately from the server and protect the 32-byte signing key.
Transfer consistent SQLite snapshots using the existing backup mechanism.
Do not copy the live SQLite file without its WAL. Do not commit the key or
checkpoint to Git or enter either in chat. Example commands on the trusted host:

    python -m app.audit.checkpoint keygen audit.key
    python -m app.audit.checkpoint seal snapshot.sqlite3 audit.key checkpoint-001.json --first
    python -m app.audit.checkpoint verify snapshot.sqlite3 audit.key checkpoint-001.json
    python -m app.audit.checkpoint seal newer.sqlite3 audit.key checkpoint-002.json --previous checkpoint-001.json

The checkpoint HMAC authenticates the database genesis, sequence and chain tip.
Key and checkpoint creation refuse to overwrite existing files. Verification
accepts later valid suffix entries and rejects a snapshot older than the
trusted checkpoint. Keep the latest checkpoint in protected storage; selecting
an older valid checkpoint weakens rollback detection. Verify from trusted
application code. This is a manual operator workflow; the web UI verifies
only the unsigned local chain. Data created after the latest checkpoint can
still be rewritten by someone with arbitrary disk/server access. The feature
does not protect against an attacker who controls both the database and
independent signing machine. A restored legitimate older backup may require
incident review and an explicitly documented new trust baseline.

## Operational limits

Validation is on demand, limited to 200,000 chain entries per scan; LIMIT and
UNAVAILABLE are not successful validation. The fingerprint journal itself is
append-only and can grow; plan checkpoint-backed archival for a production
deployment. Existing retention operates on original audit rows. This phase
covers audit_logs, not tool-call records or security events themselves. No
model receives the journal or signing key. Avoid using actual secrets in tests.

Run the unit, authentication, database, and frontend suites in CI.
