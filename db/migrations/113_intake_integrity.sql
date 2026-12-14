-- Automated intake and the integrity review.
-- intake_items: which feed items this deployment took in, per job (the mock feed's cursor). Reset and intake reset clear it.
-- integrity_reviews: a person's decision on a flagged CV (confirmed | cleared), newest row wins. History is kept.
CREATE TABLE intake_items (
  job_id text NOT NULL REFERENCES jobs(id), item_key text NOT NULL, run_id bigint, filename text NOT NULL,
  source_label text, received_at timestamptz, ingested_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (job_id, item_key)
);
CREATE TABLE integrity_reviews (
  id bigserial PRIMARY KEY, cv_id bigint NOT NULL REFERENCES cv_documents(id) ON DELETE CASCADE, job_id text NOT NULL REFERENCES jobs(id),
  decision text NOT NULL CHECK (decision IN ('confirmed', 'cleared')), note text, role text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX integrity_reviews_cv ON integrity_reviews(cv_id, id DESC);

-- Same rule as every job-linked table: rows follow the jobs the caller's app.role (and app.pod) can see. Forced for the owner too.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['intake_items', 'integrity_reviews'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY %I ON %I FOR ALL USING (job_id IN (SELECT id FROM jobs)) WITH CHECK (job_id IN (SELECT id FROM jobs))', t||'_via_job', t);
  END LOOP;
END $$;
