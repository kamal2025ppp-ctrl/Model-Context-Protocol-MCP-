ALTER TABLE approval_requests ADD COLUMN dashboard_session_id INTEGER
    REFERENCES admin_sessions(id) ON DELETE RESTRICT;
CREATE INDEX idx_approval_dashboard_session ON approval_requests(dashboard_session_id);
UPDATE approval_requests SET status='INVALIDATED' WHERE status IN ('PENDING','APPROVED');
