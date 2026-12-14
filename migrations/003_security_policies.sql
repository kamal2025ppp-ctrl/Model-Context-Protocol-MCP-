CREATE TABLE security_policies (
    id INTEGER PRIMARY KEY,
    version_no INTEGER NOT NULL UNIQUE CHECK (version_no > 0),
    rego_source TEXT NOT NULL,
    policy_data_json TEXT NOT NULL CHECK (json_valid(policy_data_json)),
    policy_hash TEXT NOT NULL CHECK (length(policy_hash) = 64 AND policy_hash NOT GLOB '*[^0-9a-f]*'),
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'ACTIVE', 'RETIRED')),
    author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    activated_at TEXT
) STRICT;
