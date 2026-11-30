-- A listener failure can leave the node-wide applied revision behind even
-- though other listeners completed the configuration pass.
ALTER TABLE nodes ADD COLUMN rule_sync_errors jsonb;
ALTER TABLE nodes ADD COLUMN rule_sync_revision bigint NOT NULL DEFAULT 0;
INSERT INTO schema_version VALUES(44);
