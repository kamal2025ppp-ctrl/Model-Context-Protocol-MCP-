CREATE TABLE notification_reads (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    role TEXT NOT NULL,
    notice TEXT NOT NULL CHECK(length(notice)=64),
    read_at TEXT NOT NULL,
    PRIMARY KEY(user_id,role,notice)
) STRICT;
CREATE INDEX notification_expiry ON notification_reads(read_at);
CREATE INDEX notifications_actor ON audit_logs(user_id,created_at);
