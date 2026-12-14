-- Second check: a stronger model re-reads chosen CVs (docs/contract.md "Second check"). Its score sits next to the first pass, never in it.
-- One row per attempt; the latest row per (job, cv) wins. status: pending (run started) | done | unavailable (no AI result, see fallback_reason).
CREATE TABLE second_pass (
  id bigserial PRIMARY KEY,
  job_id text NOT NULL REFERENCES jobs(id),
  cv_id bigint NOT NULL REFERENCES cv_documents(id) ON DELETE CASCADE,
  status text NOT NULL DEFAULT 'done' CHECK (status IN ('pending', 'done', 'unavailable')),
  model text NOT NULL, prompt_version text NOT NULL, effort text,
  score int, band text, reasons jsonb NOT NULL DEFAULT '[]', findings jsonb NOT NULL DEFAULT '[]',
  fallback_reason text, cost_usd numeric(12,6) NOT NULL DEFAULT 0, cached boolean NOT NULL DEFAULT false,
  run_id bigint, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX second_pass_latest ON second_pass(job_id, cv_id, id DESC);

-- Same rule as every job-linked table: rows follow the jobs the caller's app.role (and app.pod) can see. Forced for the owner too.
ALTER TABLE second_pass ENABLE ROW LEVEL SECURITY;
ALTER TABLE second_pass FORCE ROW LEVEL SECURITY;
CREATE POLICY second_pass_via_job ON second_pass FOR ALL USING (job_id IN (SELECT id FROM jobs)) WITH CHECK (job_id IN (SELECT id FROM jobs));
