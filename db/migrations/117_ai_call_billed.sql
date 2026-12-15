-- Real provider spend, by stored fact (docs/telemetry-coverage.md).
-- provider: which client made the call ('anthropic' = the real API, 'mock' = MockAI, NULL = no client,
-- 'unrecorded' = a priced row written before this migration, when the client was not stored).
-- billed: the call reached the provider and was charged. Mock rows report a priced cost_usd but are never billed.
ALTER TABLE ai_calls ADD COLUMN IF NOT EXISTS provider text;
-- Backfill (live nodes run ATS_AI=anthropic): an existing priced, non-cache row counts as billed. On a mock-only dev database
-- these rows were mock; they stay visible apart as provider 'unrecorded' (Grafana tile "Unrecorded $", metric unrecorded_cost_usd).
UPDATE ai_calls SET provider = 'unrecorded' WHERE provider IS NULL AND NOT cache_hit AND cost_usd > 0;
ALTER TABLE ai_calls ADD COLUMN IF NOT EXISTS billed boolean GENERATED ALWAYS AS
  (provider IN ('anthropic', 'unrecorded') AND NOT cache_hit AND (cost_usd > 0 OR tokens_in > 0 OR tokens_out > 0)) STORED;

-- purpose: why the call was made, fixed at insert time (a demo reset later clears run_id, the purpose stays).
ALTER TABLE ai_calls ADD COLUMN IF NOT EXISTS purpose text;
CREATE OR REPLACE FUNCTION ai_calls_purpose(sb text, rid bigint) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN sb = 'second_pass' THEN 'second check'
              WHEN sb = 'job_draft' THEN 'job draft'
              ELSE COALESCE((SELECT CASE r.kind WHEN 'pool' THEN 'pool ranking' WHEN 'rescore' THEN 're-score' WHEN 'second_pass' THEN 'second check'
                                                ELSE 'first-pass scoring' END FROM runs r WHERE r.id = rid), 'other') END
$$;
CREATE OR REPLACE FUNCTION ai_calls_set_purpose() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.purpose IS NULL THEN NEW.purpose := ai_calls_purpose(NEW.screened_by, NEW.run_id); END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS ai_calls_purpose ON ai_calls;
CREATE TRIGGER ai_calls_purpose BEFORE INSERT ON ai_calls FOR EACH ROW EXECUTE FUNCTION ai_calls_set_purpose();
UPDATE ai_calls SET purpose = ai_calls_purpose(screened_by, run_id) WHERE purpose IS NULL;

-- Grafana views gain the new facts at the end (CREATE OR REPLACE keeps the columns before them and the grants).
CREATE OR REPLACE VIEW tv_runs AS
  SELECT r.id, r.job_id, r.status, r.total, r.done, r.cost_usd, r.created_at, r.finished_at, r.kind
  FROM runs r WHERE r.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard');

CREATE OR REPLACE VIEW tv_ai_calls AS
  SELECT a.id, a.ts, a.run_id, a.job_id, a.model, a.tokens_in, a.tokens_out, a.cost_usd, a.cache_hit, a.latency_ms, a.screened_by, a.fallback_reason,
         a.provider, a.billed, a.credited, a.purpose
  FROM ai_calls a WHERE a.job_id IS NULL OR a.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard');
GRANT SELECT ON tv_runs, tv_ai_calls, tv_events TO grafana_ro;

-- tv_events gains shortlist_id (a number, like job_id) so Grafana can pair a guest link with its decision (time_to_decision).
CREATE OR REPLACE VIEW tv_events AS
  SELECT e.id, e.ts, e.name, e.level, e.summary, e.cost_usd, e.cached, e.metric, e.run_id, e.cv_id,
         e.props->>'job_id' AS job_id,
         (SELECT COALESCE(sum(CASE WHEN c.v ~ '^[0-9]+$' THEN c.v::int ELSE 0 END), 0)
            FROM jsonb_each_text(CASE WHEN jsonb_typeof(e.props->'counts') = 'object' THEN e.props->'counts' ELSE '{}'::jsonb END) AS c(k, v)) AS pii_count,
         e.props->>'shortlist_id' AS shortlist_id
  FROM events e
  WHERE (e.props->>'job_id' IS NULL OR e.props->>'job_id' IN (SELECT id FROM jobs WHERE confidentiality = 'standard'))
    AND (e.run_id IS NULL OR e.run_id IN (SELECT r.id FROM runs r WHERE r.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard')))
    AND (e.cv_id IS NULL OR e.cv_id IN (SELECT d.id FROM cv_documents d WHERE d.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard')))
    AND (e.props->>'shortlist_id' IS NULL OR e.props->>'shortlist_id' IN
         (SELECT s.id::text FROM shortlists s WHERE s.job_id IN (SELECT id FROM jobs WHERE confidentiality = 'standard')));
GRANT SELECT ON tv_events TO grafana_ro;
