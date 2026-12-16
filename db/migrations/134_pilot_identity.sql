-- An Access subject identifies the initiating account without copying its email into telemetry.
-- Demo and unattended activity have no verified subject. Public views keep their existing columns.
ALTER TABLE events ADD COLUMN IF NOT EXISTS actor_subject uuid;
ALTER TABLE link_access ADD COLUMN IF NOT EXISTS actor_subject uuid;
