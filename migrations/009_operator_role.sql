-- Preserve role IDs and all references while extending the fixed role allowlist.
CREATE TABLE roles_new (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL CHECK (code IN ('SYSTEM_ADMIN', 'SECURITY_ADMIN', 'APPROVER', 'AUDITOR', 'OPERATOR')) UNIQUE,
    name TEXT NOT NULL
) STRICT;

INSERT INTO roles_new (id, code, name) SELECT id, code, name FROM roles;
DROP TABLE roles;
ALTER TABLE roles_new RENAME TO roles;
