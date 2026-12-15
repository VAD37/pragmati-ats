-- Hand-offs (docs/ux/v2-api.md "Hand-offs"): what the downstream system answered for each outbox row.
-- receipt = the downstream's own reference (payroll record, ERP placement id); tried_at = the last try; done_at = delivered. Idempotent.
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS receipt text;
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS tried_at timestamptz;
ALTER TABLE outbox ADD COLUMN IF NOT EXISTS done_at timestamptz;
CREATE INDEX IF NOT EXISTS outbox_kind_port ON outbox(kind, port);
