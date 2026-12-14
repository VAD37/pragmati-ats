-- Grafana reads sanitized views only: no BYPASSRLS, no raw tables, no file names, no CV lines, no event props.
-- Views run with the owner's rights, so each one drops rows of non-standard (restricted-tier) jobs itself.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grafana_ro') THEN CREATE ROLE grafana_ro LOGIN; END IF;
  BEGIN
    ALTER ROLE grafana_ro NOBYPASSRLS;
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END $$;
REVOKE ALL ON events, ai_calls, runs, run_items FROM grafana_ro;

CREATE VIEW tv_runs AS
  SELECT r.id, r.job_id, r.status, r.total, r.done, r.cost_usd, r.created_at, r.finished_at
  FROM runs r WHERE r.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard');

CREATE VIEW tv_ai_calls AS
  SELECT a.id, a.ts, a.run_id, a.job_id, a.model, a.tokens_in, a.tokens_out, a.cost_usd, a.cache_hit, a.latency_ms, a.screened_by, a.fallback_reason
  FROM ai_calls a WHERE a.job_id IS NULL OR a.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard');

-- job_id and pii_count are derived scalars (a slug and a number); props themselves are never exposed.
CREATE VIEW tv_events AS
  SELECT e.id, e.ts, e.name, e.level, e.summary, e.cost_usd, e.cached, e.metric, e.run_id, e.cv_id,
         e.props->>'job_id' AS job_id,
         (SELECT COALESCE(sum(CASE WHEN c.v ~ '^[0-9]+$' THEN c.v::int ELSE 0 END), 0)
            FROM jsonb_each_text(CASE WHEN jsonb_typeof(e.props->'counts') = 'object' THEN e.props->'counts' ELSE '{}'::jsonb END) AS c(k, v)) AS pii_count
  FROM events e
  WHERE (e.props->>'job_id' IS NULL OR e.props->>'job_id' IN (SELECT id FROM jobs WHERE confidentiality = 'standard'))
    AND (e.run_id IS NULL OR e.run_id IN (SELECT r.id FROM runs r WHERE r.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard')))
    AND (e.cv_id IS NULL OR e.cv_id IN (SELECT d.id FROM cv_documents d WHERE d.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard')))
    AND (e.props->>'shortlist_id' IS NULL OR e.props->>'shortlist_id' IN
         (SELECT s.id::text FROM shortlists s WHERE s.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard')));
-- (positive lists: if the view owner is ever subject to RLS, restricted rows still drop out instead of leaking)

GRANT SELECT ON tv_runs, tv_ai_calls, tv_events TO grafana_ro;
