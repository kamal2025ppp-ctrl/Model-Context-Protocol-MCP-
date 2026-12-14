# Database milestone

Source: MCP_Sentinel_Chapters_1_4_Reviewed.docx, section 3.9, data dictionary and index table. Not the rejected university-guide revision. All 15 domain tables and dictionary fields retain their original names/types. Added implementation constraints: STRICT SQLite tables, SHA-256 lowercase hex validation, positive version numbers, foreign-key RESTRICT, only an ALLOW decision may have an execution state other than NOT_SENT. The internal schema_migrations table is not a domain entity.

Initialize after installing dependencies:

```powershell
.\.venv\Scripts\python.exe -m app.database init data/sentinel.sqlite3
.\.venv\Scripts\python.exe -m app.database check data/sentinel.sqlite3
.\.venv\Scripts\python.exe -m app.database backup data/sentinel.sqlite3 backups/snapshot.sqlite3
.\.venv\Scripts\python.exe -m app.database restore backups/snapshot.sqlite3 data/restored.sqlite3
.\.venv\Scripts\python.exe -m pytest -q tests/database
```

Only roles, permission definitions, role bindings and defaults are seeded. No accounts, live credentials, approved tools, active policy, sample alerts or metrics are created. Permission codes and setting keys are implementation names; later services must enforce their scopes, expiry, canonical UTC timestamp formatting, valid transitions, redaction and atomic one-use approvals. A DB constraint alone does not implement those security checks. Fixed roles are not a public CRUD surface. For production-like use, restrict the data and backup directories to the service account using NTFS or OS file permissions; Python does not set Windows ACLs. Backups use SQLite online backup; restore only to a new file, with integrity checks. Automatic daily retention/pruning and audited maintenance orchestration will be added in the maintenance milestone; no automatic deletion yet.

No REST or MCP endpoint is exposed during this milestone. The existing CI workflow discovers database tests on Linux and Windows.
