-- app role: RLS applies because the app does SET LOCAL ROLE ats_app (non-owner, non-superuser).
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ats_app') THEN CREATE ROLE ats_app NOLOGIN; END IF;
END $$;

CREATE TABLE pods (id text PRIMARY KEY, name text NOT NULL, client_name text NOT NULL);

CREATE TABLE jobs (
  id text PRIMARY KEY, title text NOT NULL, unit text, pod_id text REFERENCES pods(id),
  confidentiality text NOT NULL DEFAULT 'standard',
  criteria jsonb NOT NULL, confirmed boolean NOT NULL DEFAULT true,
  preloaded jsonb NOT NULL DEFAULT '[]', demo_batch jsonb NOT NULL DEFAULT '[]'
);

CREATE TABLE candidates (
  id bigserial PRIMARY KEY, dedupe_hash text UNIQUE NOT NULL, display_name text NOT NULL,
  source_type text NOT NULL DEFAULT 'external_direct'
    CHECK (source_type IN ('internal_bench','external_direct','external_agency')),
  agency text, agency_ownership_expires_at timestamptz, bench_rolloff_date date,
  global_lock_status text NOT NULL DEFAULT 'AVAILABLE'
    CHECK (global_lock_status IN ('AVAILABLE','SOFT_LOCKED','HARD_LOCKED','PLACED')),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE runs (
  id bigserial PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id), status text NOT NULL DEFAULT 'queued',
  total int NOT NULL DEFAULT 0, done int NOT NULL DEFAULT 0, cost_usd numeric(12,6) NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz
);

CREATE TABLE cv_documents (
  id bigserial PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id),
  candidate_id bigint REFERENCES candidates(id), filename text NOT NULL, raw_sha256 text NOT NULL,
  display_name text NOT NULL, source_type text NOT NULL DEFAULT 'external_direct', agency text,
  ingest text NOT NULL DEFAULT 'complete', flags jsonb NOT NULL DEFAULT '[]',
  extraction jsonb, parsed_meta jsonb NOT NULL DEFAULT '{}', pii_counts jsonb NOT NULL DEFAULT '{}',
  run_id bigint, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX cv_documents_job ON cv_documents(job_id);

CREATE TABLE cv_lines (
  cv_id bigint NOT NULL REFERENCES cv_documents(id) ON DELETE CASCADE, line_id text NOT NULL,
  page int NOT NULL, n int NOT NULL, zone text NOT NULL DEFAULT '', raw_text text NOT NULL, masked_text text NOT NULL,
  PRIMARY KEY (cv_id, line_id)
);

CREATE TABLE run_items (
  id bigserial PRIMARY KEY, run_id bigint NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  cv_id bigint, filename text NOT NULL, stage text NOT NULL DEFAULT 'queued', ingest text NOT NULL DEFAULT 'partial'
);

CREATE TABLE extraction_cache (key text PRIMARY KEY, facts jsonb NOT NULL, model text, cost_usd numeric(12,6) DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE scores (
  cv_id bigint NOT NULL REFERENCES cv_documents(id) ON DELETE CASCADE, job_id text NOT NULL REFERENCES jobs(id),
  score int NOT NULL, band text NOT NULL, bucket text NOT NULL, reason text NOT NULL, rule_version text NOT NULL,
  detail jsonb NOT NULL, screened_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (cv_id, job_id)
);

CREATE TABLE submittals (
  id bigserial PRIMARY KEY, candidate_id bigint NOT NULL REFERENCES candidates(id), job_id text NOT NULL REFERENCES jobs(id),
  pod_id text NOT NULL REFERENCES pods(id), status text NOT NULL DEFAULT 'SUBMITTED',
  created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (candidate_id, job_id, pod_id)
);

CREATE TABLE shortlists (id bigserial PRIMARY KEY, job_id text NOT NULL REFERENCES jobs(id), created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE shortlist_items (
  shortlist_id bigint NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE, cv_id bigint NOT NULL REFERENCES cv_documents(id),
  position int NOT NULL, PRIMARY KEY (shortlist_id, cv_id)
);

CREATE TABLE guest_links (
  id bigserial PRIMARY KEY, shortlist_id bigint NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE,
  token_hash text UNIQUE NOT NULL, expires_at timestamptz NOT NULL, revoked boolean NOT NULL DEFAULT false,
  blind boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE guest_answers (
  id bigserial PRIMARY KEY, link_id bigint NOT NULL REFERENCES guest_links(id) ON DELETE CASCADE,
  ref text NOT NULL, action text NOT NULL, reason text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE overrides (
  id bigserial PRIMARY KEY, cv_id bigint NOT NULL REFERENCES cv_documents(id) ON DELETE CASCADE, job_id text NOT NULL REFERENCES jobs(id),
  band text NOT NULL, original_band text, reason text, role text, created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE events (id bigserial PRIMARY KEY, ts timestamptz NOT NULL DEFAULT now(), name text NOT NULL, props jsonb NOT NULL DEFAULT '{}', metric text,
  summary text NOT NULL DEFAULT '', cost_usd numeric(12,6) NOT NULL DEFAULT 0, level text NOT NULL DEFAULT 'info', actor text NOT NULL DEFAULT 'system',
  run_id bigint, cv_id bigint);
CREATE INDEX events_run ON events(run_id);
CREATE TABLE ai_calls (
  id bigserial PRIMARY KEY, ts timestamptz NOT NULL DEFAULT now(), run_id bigint, job_id text, cv_id bigint, model text,
  tokens_in int DEFAULT 0, tokens_out int DEFAULT 0, cost_usd numeric(12,6) NOT NULL DEFAULT 0,
  cache_hit boolean NOT NULL DEFAULT false, latency_ms int DEFAULT 0, screened_by text, fallback_reason text
);
CREATE TABLE outbox (
  id bigserial PRIMARY KEY, kind text NOT NULL, port text NOT NULL, payload jsonb NOT NULL, idempotency_key text UNIQUE NOT NULL,
  attempts int NOT NULL DEFAULT 0, status text NOT NULL DEFAULT 'pending', next_at timestamptz NOT NULL DEFAULT now(),
  last_error text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE settings (key text PRIMARY KEY, value jsonb);
INSERT INTO settings VALUES ('ai_on','true'),('fault','null'),('kill_reason','null'),('budget_held','false');

-- tier -> role map used by the RLS policy; filled from tenant config at boot
CREATE TABLE rls_tier_roles (tier text NOT NULL, role text NOT NULL, PRIMARY KEY (tier, role));
INSERT INTO rls_tier_roles VALUES ('exec_band_L9','exec_hr'),('exec_band_L9','fde'),('exec_band_L9','admin');

-- Row-level security, forced even for the table owner. app.role is set per transaction (SET LOCAL).
ALTER TABLE jobs ENABLE ROW LEVEL SECURITY; ALTER TABLE jobs FORCE ROW LEVEL SECURITY;
CREATE POLICY jobs_tier ON jobs FOR ALL
  USING (confidentiality = 'standard' OR EXISTS (
    SELECT 1 FROM rls_tier_roles t WHERE t.tier = jobs.confidentiality AND t.role = current_setting('app.role', true)))
  WITH CHECK (true);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['cv_documents','scores','runs','shortlists','submittals','overrides'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY %I ON %I FOR ALL USING (job_id IN (SELECT id FROM jobs)) WITH CHECK (job_id IN (SELECT id FROM jobs))', t||'_via_job', t);
  END LOOP;
END $$;
ALTER TABLE cv_lines ENABLE ROW LEVEL SECURITY; ALTER TABLE cv_lines FORCE ROW LEVEL SECURITY;
CREATE POLICY cv_lines_via_cv ON cv_lines FOR ALL USING (cv_id IN (SELECT id FROM cv_documents)) WITH CHECK (cv_id IN (SELECT id FROM cv_documents));
ALTER TABLE run_items ENABLE ROW LEVEL SECURITY; ALTER TABLE run_items FORCE ROW LEVEL SECURITY;
CREATE POLICY run_items_via_run ON run_items FOR ALL USING (run_id IN (SELECT id FROM runs)) WITH CHECK (run_id IN (SELECT id FROM runs));
ALTER TABLE shortlist_items ENABLE ROW LEVEL SECURITY; ALTER TABLE shortlist_items FORCE ROW LEVEL SECURITY;
CREATE POLICY shortlist_items_via_sl ON shortlist_items FOR ALL USING (shortlist_id IN (SELECT id FROM shortlists)) WITH CHECK (shortlist_id IN (SELECT id FROM shortlists));
