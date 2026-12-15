-- Reviewer flow (docs/contract.md "Reviewer links, decisions, next step"): one review link per named reviewer, sent through the outbox.
-- guest_links already has ENABLE + FORCE row security and follows its shortlist (110_pod_isolation.sql): the new columns sit under that policy.
ALTER TABLE guest_links ADD COLUMN IF NOT EXISTS audience text;          -- who the link was prepared for ("Risk Committee"); NULL = old single link
ALTER TABLE guest_links ADD COLUMN IF NOT EXISTS email text;             -- where the mail port sent it
ALTER TABLE guest_links ADD COLUMN IF NOT EXISTS delivered_at timestamptz;  -- set when the outbox delivered the mail
CREATE INDEX IF NOT EXISTS guest_answers_link_ref ON guest_answers(link_id, ref, id DESC);

-- A send now creates a submittal per person. A deployment without pods has no pod to put on it.
-- submittals keeps its policy (ENABLE + FORCE, via the job, 001_init.sql).
ALTER TABLE submittals ALTER COLUMN pod_id DROP NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS submittals_once_no_pod ON submittals(candidate_id, job_id) WHERE pod_id IS NULL;
