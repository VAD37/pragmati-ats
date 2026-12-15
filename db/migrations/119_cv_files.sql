-- Original CV files (ux2-file): the bytes as received, so a recruiter can open the real document inside the app.
-- One row per distinct file (content-addressed by the SHA-256 already on cv_documents): a pool copy between jobs reuses the row.
-- Read through a document the caller can see (cv_documents RLS: job tier and pod), so a pod-scoped role never reads another pod's file.
-- Erasure and demo reset delete the bytes (core/ats_core/erasure.py, reset.py). Size is capped at ingest (parse.MAX_BYTES, 10 MB).
CREATE TABLE IF NOT EXISTS cv_files (
  raw_sha256 text PRIMARY KEY,
  mime text NOT NULL,
  size int NOT NULL CHECK (size >= 0 AND size <= 10485760),
  bytes bytea NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE cv_files ENABLE ROW LEVEL SECURITY; ALTER TABLE cv_files FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS cv_files_via_cv ON cv_files;
CREATE POLICY cv_files_via_cv ON cv_files FOR ALL
  USING (raw_sha256 IN (SELECT raw_sha256 FROM cv_documents))
  WITH CHECK (raw_sha256 IN (SELECT raw_sha256 FROM cv_documents));
