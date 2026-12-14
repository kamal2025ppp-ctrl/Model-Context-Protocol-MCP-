# SQLite migrations

The 15 domain tables will be implemented in the database milestone. This directory is reserved for ordered SQL migrations, version tracking and rollback/backup documentation. No schema is initialized by this scaffold. Use Python's standard sqlite3 module; enable foreign keys on every connection and validate WAL on a disk database. Do not commit live databases or credentials.
