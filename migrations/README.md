# SQLite migrations

Eleven ordered SQL files implement the 15 domain tables in section 3.9 of the approved four-chapter report. One additional internal STRICT table, schema_migrations, records migration checksums and timestamps. SQLite 3.37+ with JSON functions and WAL is required. Existing migrations are immutable; add numbered migrations for future changes. The runner rejects changed, missing, duplicate or non-contiguous migration history and applies changes atomically. All foreign keys restrict deletion of referenced records. Do not store secrets or live databases in Git.

Migration 009 rebuilds the roles table to extend its fixed allowlist; original IDs are copied. The migration transaction temporarily disables foreign-key enforcement only on the migration connection and validates all references before commit, then restores enforcement. No domain table or field is added.

Migration 011 adds the append-only audit fingerprint chain and protection triggers. Existing audit rows are preserved. See docs/audit-integrity.md for operational verification and independent checkpoints.
