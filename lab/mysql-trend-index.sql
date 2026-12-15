SET @stmt = IF(EXISTS(SELECT 1 FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='audit_log' AND index_name='ix_audit_action_time'),'SELECT 1','CREATE INDEX ix_audit_action_time ON audit_log(action,at_time)');
PREPARE audit_index FROM @stmt;
EXECUTE audit_index;
DEALLOCATE PREPARE audit_index;
