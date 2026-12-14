CREATE TABLE approval_requests (
    id TEXT PRIMARY KEY NOT NULL,
    call_id TEXT NOT NULL UNIQUE REFERENCES tool_calls(id) ON DELETE RESTRICT,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'CONSUMED', 'INVALIDATED')),
    reviewer_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
    review_note TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    reviewed_at TEXT,
    consumed_at TEXT
) STRICT;
