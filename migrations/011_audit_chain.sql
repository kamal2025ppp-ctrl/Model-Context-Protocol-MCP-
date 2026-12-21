-- Record audit row fingerprints and all authorized changes without copying raw data.
CREATE TABLE audit_chain (
    seq INTEGER PRIMARY KEY CHECK(seq>0),
    audit_id INTEGER NOT NULL,
    operation TEXT NOT NULL CHECK(operation IN ('GENESIS','INSERT','UPDATE','DELETE')),
    row_hash TEXT NOT NULL CHECK(length(row_hash)=64),
    previous_hash TEXT NOT NULL CHECK(length(previous_hash)=64),
    chain_hash TEXT NOT NULL CHECK(length(chain_hash)=64)
) STRICT;
CREATE INDEX ix_audit_chain_audit_id_seq ON audit_chain(audit_id,seq);
CREATE VIEW audit_chain_append AS SELECT audit_id,operation,row_hash FROM audit_chain;
CREATE TRIGGER audit_chain_append_entry INSTEAD OF INSERT ON audit_chain_append
BEGIN
    INSERT INTO audit_chain(seq,audit_id,operation,row_hash,previous_hash,chain_hash)
    SELECT seq,NEW.audit_id,NEW.operation,NEW.row_hash,prev,
        audit_digest('chain-v1',seq,NEW.audit_id,NEW.operation,NEW.row_hash,prev)
    FROM (
        SELECT coalesce((SELECT max(seq) FROM audit_chain),0)+1 AS seq,
        coalesce((SELECT chain_hash FROM audit_chain ORDER BY seq DESC LIMIT 1),
            '0000000000000000000000000000000000000000000000000000000000000000') AS prev
    );
END;
CREATE TRIGGER audit_chain_no_update BEFORE UPDATE ON audit_chain BEGIN
    SELECT RAISE(ABORT,'AUDIT_CHAIN_IMMUTABLE');
END;
CREATE TRIGGER audit_chain_no_delete BEFORE DELETE ON audit_chain BEGIN
    SELECT RAISE(ABORT,'AUDIT_CHAIN_IMMUTABLE');
END;

INSERT INTO audit_chain_append VALUES(0,'GENESIS',lower(hex(randomblob(32))));
INSERT INTO audit_chain_append
SELECT id,'INSERT',audit_digest('row-v1',id,user_id,agent_id,call_id,event_code,object_ref,outcome,details_json,created_at) FROM audit_logs ORDER BY id;

CREATE TRIGGER audit_log_protect_update BEFORE UPDATE ON audit_logs BEGIN
    SELECT CASE WHEN audit_mutation()<>'correction' OR NEW.id<>OLD.id
        THEN RAISE(ABORT,'AUDIT_MUTATION_FORBIDDEN') END;
    SELECT CASE WHEN NOT EXISTS(
        SELECT 1 FROM audit_chain WHERE seq=(SELECT max(seq) FROM audit_chain WHERE audit_id=OLD.id)
        AND operation IN ('INSERT','UPDATE') AND row_hash=audit_digest('row-v1',OLD.id,OLD.user_id,OLD.agent_id,OLD.call_id,OLD.event_code,OLD.object_ref,OLD.outcome,OLD.details_json,OLD.created_at)
    ) THEN RAISE(ABORT,'AUDIT_ROW_CHANGED') END;
END;
CREATE TRIGGER audit_log_protect_delete BEFORE DELETE ON audit_logs BEGIN
    SELECT CASE WHEN audit_mutation()<>'retention'
        THEN RAISE(ABORT,'AUDIT_MUTATION_FORBIDDEN') END;
    SELECT CASE WHEN NOT EXISTS(
        SELECT 1 FROM audit_chain WHERE seq=(SELECT max(seq) FROM audit_chain WHERE audit_id=OLD.id)
        AND operation IN ('INSERT','UPDATE') AND row_hash=audit_digest('row-v1',OLD.id,OLD.user_id,OLD.agent_id,OLD.call_id,OLD.event_code,OLD.object_ref,OLD.outcome,OLD.details_json,OLD.created_at)
    ) THEN RAISE(ABORT,'AUDIT_ROW_CHANGED') END;
END;
CREATE TRIGGER audit_log_insert_chain AFTER INSERT ON audit_logs BEGIN
    INSERT INTO audit_chain_append VALUES(NEW.id,'INSERT',audit_digest('row-v1',NEW.id,NEW.user_id,NEW.agent_id,NEW.call_id,NEW.event_code,NEW.object_ref,NEW.outcome,NEW.details_json,NEW.created_at));
END;
CREATE TRIGGER audit_log_update_chain AFTER UPDATE ON audit_logs BEGIN
    INSERT INTO audit_chain_append VALUES(NEW.id,'UPDATE',audit_digest('row-v1',NEW.id,NEW.user_id,NEW.agent_id,NEW.call_id,NEW.event_code,NEW.object_ref,NEW.outcome,NEW.details_json,NEW.created_at));
END;
CREATE TRIGGER audit_log_delete_chain AFTER DELETE ON audit_logs BEGIN
    INSERT INTO audit_chain_append VALUES(OLD.id,'DELETE',audit_digest('row-v1',OLD.id,OLD.user_id,OLD.agent_id,OLD.call_id,OLD.event_code,OLD.object_ref,OLD.outcome,OLD.details_json,OLD.created_at));
END;
