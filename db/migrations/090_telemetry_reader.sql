-- Read-only role for Grafana. No password here: deploy/compose.telemetry.yml sets it from env at boot.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grafana_ro') THEN CREATE ROLE grafana_ro LOGIN; END IF;
  BEGIN
    ALTER ROLE grafana_ro BYPASSRLS;   -- runs/run_items carry job-tier RLS; Grafana shows aggregates only
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END $$;
ALTER ROLE grafana_ro SET default_transaction_read_only = on;
GRANT USAGE ON SCHEMA public TO grafana_ro;
GRANT SELECT ON events, ai_calls, runs, run_items TO grafana_ro;
