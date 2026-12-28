-- Existing MySQL 8 installations only. Back up the campus database and run
-- as a migration administrator before switching both web nodes to this build.
-- Fresh installations already have these definitions in init.sql.
USE campus;
CREATE TABLE IF NOT EXISTS agent_workflow_batch (
    batch_id VARCHAR(36) PRIMARY KEY,
    owner_uid VARCHAR(64) NOT NULL,
    state VARCHAR(32) NOT NULL,
    revision INT NOT NULL,
    expires BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL
);
ALTER TABLE agent_workflow_batch MODIFY COLUMN state VARCHAR(32) NOT NULL;

-- MySQL 8 does not support ADD COLUMN IF NOT EXISTS. Resume safely after a partial upgrade.
SET @ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema = DATABASE()
        AND table_name = 'agent_workflow' AND column_name = 'batch_id'
), 'SELECT 1', 'ALTER TABLE agent_workflow ADD COLUMN batch_id VARCHAR(36)');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;

SET @ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema = DATABASE()
        AND table_name = 'agent_workflow' AND column_name = 'batch_index'
), 'SELECT 1', 'ALTER TABLE agent_workflow ADD COLUMN batch_index INT NOT NULL DEFAULT 0');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;

SET @ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.statistics WHERE table_schema = DATABASE()
        AND table_name = 'agent_workflow' AND index_name = 'ix_agent_workflow_batch'
), 'SELECT 1', 'CREATE INDEX ix_agent_workflow_batch ON agent_workflow(batch_id, batch_index)');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;
