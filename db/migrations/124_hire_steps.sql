-- Hire steps (core/ats_core/steps.py): the interview and the offer are real steps with data, and a reviewer's answer can be reopened.
-- submittals keeps its policy (ENABLE + FORCE, via the job, 001_init.sql): the new columns sit under it. Idempotent.
ALTER TABLE submittals ADD COLUMN IF NOT EXISTS interview_at timestamptz;   -- set on the move to INTERVIEW_FINAL
ALTER TABLE submittals ADD COLUMN IF NOT EXISTS interview_place text;       -- optional place or meeting link text
ALTER TABLE submittals ADD COLUMN IF NOT EXISTS offer_amount bigint;        -- monthly, in offer_currency; only on a tenant whose offer takes an amount
ALTER TABLE submittals ADD COLUMN IF NOT EXISTS offer_currency text;
ALTER TABLE submittals ADD COLUMN IF NOT EXISTS start_date date;            -- the offer step on a tenant without amounts (and optional elsewhere)
ALTER TABLE submittals ADD COLUMN IF NOT EXISTS offer_set_at timestamptz;

-- A reviewer's answer for one person, reopened: the recruiter asked again after a hold, or the offer amount changed after the
-- reviewer approved (the salary-edit freeze). An answer older than the newest reset for (shortlist, audience, ref) counts as pending.
-- note: the recruiter's one line on `ask_again` (mailed to the reviewer); never in an event.
CREATE TABLE IF NOT EXISTS answer_resets (
  id bigserial PRIMARY KEY,
  shortlist_id bigint NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE,
  audience text NOT NULL,
  ref text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('ask_again', 'offer_changed')),
  note text,
  actor text,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS answer_resets_sl ON answer_resets(shortlist_id, ref, id DESC);
ALTER TABLE answer_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE answer_resets FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS answer_resets_via_sl ON answer_resets;
CREATE POLICY answer_resets_via_sl ON answer_resets FOR ALL
  USING (shortlist_id IN (SELECT id FROM shortlists)) WITH CHECK (shortlist_id IN (SELECT id FROM shortlists));
