CREATE TABLE response_rules (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL CHECK (version > 0),
    threshold INTEGER NOT NULL CHECK (threshold BETWEEN 2 AND 50),
    window_seconds INTEGER NOT NULL CHECK (window_seconds BETWEEN 10 AND 3600),
    hold_minutes INTEGER NOT NULL CHECK (hold_minutes BETWEEN 0 AND 1440),
    review_score INTEGER NOT NULL CHECK (review_score BETWEEN 1 AND 100)
) STRICT;
INSERT INTO response_rules VALUES (1, 1, 5, 60, 0, 76);

-- The latest hold is independent of administrative enable/disable.
-- An incident key is retained without pinning expired tool call history.
CREATE TABLE agent_holds (
    agent_id INTEGER PRIMARY KEY REFERENCES agents(id) ON DELETE RESTRICT,
    call_id TEXT NOT NULL UNIQUE,
    started_at TEXT NOT NULL,
    until_at TEXT,
    released_at TEXT,
    reason TEXT NOT NULL,
    rule_version INTEGER NOT NULL
) STRICT;
CREATE INDEX ix_hold_agent ON agent_holds(agent_id);
CREATE INDEX ix_hold_start ON agent_holds(started_at);
