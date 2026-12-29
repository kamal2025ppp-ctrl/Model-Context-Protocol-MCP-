CREATE TABLE risk_profiles (
    version INTEGER PRIMARY KEY,
    settings TEXT NOT NULL CHECK(json_valid(settings)),
    author INTEGER REFERENCES users(id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL
) STRICT;
CREATE INDEX risk_author ON risk_profiles(author);
INSERT INTO risk_profiles VALUES
(1,'{"weights":[20,15,15,15,10,10,10,5],"limits":[25,50,75],"tools":[],"resources":[]}',NULL,strftime('%Y-%m-%dT%H:%M:%fZ','now'));

CREATE TABLE risk_scores (
    call_id TEXT PRIMARY KEY REFERENCES tool_calls(id) ON DELETE CASCADE,
    owner INTEGER NOT NULL,
    server INTEGER,
    version INTEGER NOT NULL REFERENCES risk_profiles(version) ON DELETE RESTRICT,
    points TEXT NOT NULL CHECK(json_valid(points)),
    score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
    band INTEGER NOT NULL CHECK(band BETWEEN 0 AND 3)
) STRICT;
CREATE INDEX risk_version ON risk_scores(version);
CREATE INDEX risk_owner ON risk_scores(owner);
CREATE INDEX risk_band ON risk_scores(band);
CREATE INDEX risk_activity ON tool_calls(agent_id,created_at,decision);
