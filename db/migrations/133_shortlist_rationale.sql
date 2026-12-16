-- Older shortlists and clients have no recorded justification.
ALTER TABLE shortlist_items ADD COLUMN IF NOT EXISTS rationale text;
