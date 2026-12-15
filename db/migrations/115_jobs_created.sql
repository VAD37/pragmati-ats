-- Jobs made in the demo (POST /api/jobs): when, by which role, and the masked job text they came from. Seeded jobs keep created_by NULL.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS created_by text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS jd_text text;
-- score-pool copies one CV per candidate into a job: at most one pool copy per (job, candidate)
CREATE UNIQUE INDEX IF NOT EXISTS cv_documents_pool_once ON cv_documents(job_id, candidate_id) WHERE parsed_meta ? 'pool_from';
