-- Approved demo packages survive the demo reset and stay outside the app-role grants.
CREATE SCHEMA ats_private;
REVOKE ALL ON SCHEMA ats_private FROM PUBLIC, ats_app;
CREATE TABLE ats_private.demo_pool (
  tenant text PRIMARY KEY,
  package jsonb NOT NULL
);

CREATE TABLE ats_private.demo_person (
  tenant text NOT NULL REFERENCES ats_private.demo_pool(tenant) ON DELETE CASCADE,
  pos integer NOT NULL,
  job_id text NOT NULL,
  filename text NOT NULL,
  alias text NOT NULL,
  raw_sha256 text NOT NULL,
  pdf bytea NOT NULL,
  key text NOT NULL,
  result jsonb,
  PRIMARY KEY (tenant, pos),
  UNIQUE (tenant, job_id, raw_sha256)
);
