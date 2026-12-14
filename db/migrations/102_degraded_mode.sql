-- Degraded mode: windows, support tickets, allowance requests, credited ledger rows, link disclosure.
CREATE TABLE degraded_windows (
  id bigserial PRIMARY KEY, cause text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(), ended_at timestamptz,
  ticket_ref text, cvs_affected int NOT NULL DEFAULT 0, actor text, reason text
);
CREATE INDEX degraded_windows_open ON degraded_windows(cause) WHERE ended_at IS NULL;
CREATE TABLE support_tickets (
  ref text PRIMARY KEY, ticket_id text, kind text NOT NULL, severity text NOT NULL, summary text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'opening', created_at timestamptz NOT NULL DEFAULT now(), received_at timestamptz,
  target_minutes int, notes jsonb NOT NULL DEFAULT '[]', window_id bigint
);
CREATE TABLE allowance_requests (
  id bigserial PRIMARY KEY, amount_usd numeric(12,2) NOT NULL, reason text NOT NULL, status text NOT NULL DEFAULT 'pending',
  ticket_ref text, requested_by text, note text, created_at timestamptz NOT NULL DEFAULT now(), decided_at timestamptz
);
CREATE SEQUENCE support_ticket_seq START 412;
ALTER TABLE ai_calls ADD COLUMN credited boolean NOT NULL DEFAULT false;
ALTER TABLE runs ADD COLUMN kind text NOT NULL DEFAULT 'upload';
ALTER TABLE guest_links ADD COLUMN keyword_only_count int NOT NULL DEFAULT 0;
ALTER TABLE guest_links ADD COLUMN keyword_cv_ids jsonb NOT NULL DEFAULT '[]';
ALTER TABLE guest_links ADD COLUMN rescored_note jsonb;
INSERT INTO settings VALUES ('provider_hold','null') ON CONFLICT DO NOTHING;
