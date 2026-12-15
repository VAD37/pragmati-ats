-- Chasing a reviewer (core/ats_core/chase.py): when the last reminder went out for a review link, and how many so far.
-- guest_links keeps its policy (ENABLE + FORCE, follows its shortlist): the new columns sit under it. Idempotent.
ALTER TABLE guest_links ADD COLUMN IF NOT EXISTS reminded_at timestamptz;
ALTER TABLE guest_links ADD COLUMN IF NOT EXISTS reminders integer NOT NULL DEFAULT 0;
