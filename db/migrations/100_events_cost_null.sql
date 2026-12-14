-- docs/ux/logs.md: events with no cost store NULL (not 0); cache hits and $0 re-sorts carry cached=true.
ALTER TABLE events ALTER COLUMN cost_usd DROP NOT NULL;
ALTER TABLE events ALTER COLUMN cost_usd DROP DEFAULT;
ALTER TABLE events ADD COLUMN IF NOT EXISTS cached boolean NOT NULL DEFAULT false;
UPDATE events SET cost_usd = NULL WHERE cost_usd = 0 AND name NOT IN ('ai.call','extraction.cached','list.filtered','run.finished','ai.fallback');
