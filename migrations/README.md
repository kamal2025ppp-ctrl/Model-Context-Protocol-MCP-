# SQLite migrations

Eight ordered SQL files implement the 15 domain tables in section 3.9 of the approved four-chapter report. One additional internal STRICT table, schema_migrations, records migration checksums and timestamps. SQLite 3.37+ with JSON functions and WAL is required. Existing migrations are immutable; add numbered migrations for future changes. The runner rejects changed, missing, duplicate or non-contiguous migration history and applies changes atomically. All foreign keys restrict deletion of referenced records. Do not store secrets or live databases in Git.
