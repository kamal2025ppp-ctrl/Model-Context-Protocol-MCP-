CREATE TABLE security_events (
    id INTEGER PRIMARY KEY,
    call_id TEXT REFERENCES tool_calls(id) ON DELETE RESTRICT,
    definition_id INTEGER REFERENCES tool_definitions(id) ON DELETE RESTRICT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH')),
    details_json TEXT NOT NULL CHECK (json_valid(details_json)),
    review_status TEXT NOT NULL CHECK (review_status IN ('OPEN', 'ACKNOWLEDGED', 'CLOSED')),
    reviewer_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE audit_logs (
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
    agent_id INTEGER REFERENCES agents(id) ON DELETE RESTRICT,
    call_id TEXT REFERENCES tool_calls(id) ON DELETE RESTRICT,
    event_code TEXT NOT NULL,
    object_ref TEXT,
    outcome TEXT NOT NULL,
    details_json TEXT NOT NULL CHECK (json_valid(details_json)),
    created_at TEXT NOT NULL
) STRICT;
