-- Erasure (Decree 13): the candidate's text, name and contact hash go; scores and events stay against a tombstone.
-- The receipt keeps a SHA-256 of the erased record so the erasure can be proven without keeping the record.
ALTER TABLE candidates ADD COLUMN erased_at timestamptz;
CREATE SEQUENCE erasure_receipt_seq START 1;
CREATE TABLE erasure_receipts (
  id bigserial PRIMARY KEY, receipt text UNIQUE NOT NULL, candidate_ref text NOT NULL,
  erased_at timestamptz NOT NULL DEFAULT now(), erased_by text NOT NULL, record_sha256 text NOT NULL, n_docs int NOT NULL DEFAULT 0
);
