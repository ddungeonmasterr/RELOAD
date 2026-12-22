-- One shared studio, preserving identifiers and all existing working records.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM reload_migrations WHERE version=4) THEN
        UPDATE accounts SET workspace_id=1 WHERE workspace_id<>1;
        UPDATE projects SET workspace_id=1 WHERE workspace_id<>1;
        UPDATE expert_assessments SET workspace_id=1 WHERE workspace_id<>1;
        UPDATE ai_analyses SET workspace_id=1 WHERE workspace_id<>1;
        UPDATE strategy_runs SET workspace_id=1 WHERE workspace_id<>1;
        UPDATE activity_log SET workspace_id=1 WHERE workspace_id<>1;
        UPDATE mail_deliveries SET workspace_id=1 WHERE workspace_id<>1;
        INSERT INTO reload_migrations(version) VALUES(4);
    END IF;
END $$;
ALTER TABLE projects ADD COLUMN IF NOT EXISTS assigned_to BIGINT REFERENCES accounts(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS projects_assigned_to_idx ON projects(assigned_to);
