CREATE TABLE call_origins (
    call_id TEXT PRIMARY KEY REFERENCES tool_calls(id) ON DELETE CASCADE,
    channel TEXT NOT NULL CHECK(channel IN ('DASHBOARD','MCP_BEARER')),
    actor INTEGER
) STRICT;

CREATE TABLE investigations (
    id INTEGER PRIMARY KEY,
    investigator INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    severity TEXT NOT NULL CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    opened TEXT NOT NULL,
    closed TEXT,
    finding TEXT,
    recommendation TEXT
) STRICT;
CREATE INDEX investigator_cases ON investigations(investigator);

CREATE TABLE evidence (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE RESTRICT,
    call_id TEXT,
    event_id INTEGER,
    captured TEXT NOT NULL,
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    digest TEXT NOT NULL CHECK(length(digest)=64),
    CHECK(call_id IS NOT NULL OR event_id IS NOT NULL)
) STRICT;
CREATE INDEX evidence_cases ON evidence(case_id);
CREATE INDEX evidence_calls ON evidence(call_id);
CREATE INDEX evidence_events ON evidence(event_id);
CREATE TRIGGER evidence_fixed BEFORE UPDATE ON evidence
BEGIN
    SELECT RAISE(ABORT,'Evidence is immutable');
END;
CREATE TRIGGER evidence_retained BEFORE DELETE ON evidence
BEGIN
    SELECT RAISE(ABORT,'Evidence is immutable');
END;
