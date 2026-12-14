CREATE TABLE mcp_servers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    profile_key TEXT NOT NULL UNIQUE,
    protocol_version TEXT NOT NULL,
    is_enabled INTEGER NOT NULL CHECK (is_enabled IN (0, 1)),
    last_seen_at TEXT
) STRICT;

CREATE TABLE tools (
    id INTEGER PRIMARY KEY,
    server_id INTEGER NOT NULL REFERENCES mcp_servers(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    public_name TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'ACTIVE', 'SUSPENDED', 'DISABLED')),
    created_at TEXT NOT NULL,
    UNIQUE (server_id, name)
) STRICT;

CREATE TABLE tool_definitions (
    id INTEGER PRIMARY KEY,
    tool_id INTEGER NOT NULL REFERENCES tools(id) ON DELETE RESTRICT,
    version_no INTEGER NOT NULL CHECK (version_no > 0),
    definition_json TEXT NOT NULL CHECK (json_valid(definition_json)),
    definition_hash TEXT NOT NULL CHECK (length(definition_hash) = 64 AND definition_hash NOT GLOB '*[^0-9a-f]*'),
    resource_binding_json TEXT CHECK (resource_binding_json IS NULL OR json_valid(resource_binding_json)),
    review_status TEXT NOT NULL CHECK (review_status IN ('PENDING', 'APPROVED', 'REJECTED', 'SUPERSEDED')),
    reviewer_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
    reviewed_at TEXT,
    review_note TEXT,
    discovered_at TEXT NOT NULL,
    UNIQUE (tool_id, version_no)
) STRICT;
