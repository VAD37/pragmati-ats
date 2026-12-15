-- Imports (docs/ux/v2-api.md "Imports"): a job made from an HCM requisition or ERP demand keeps that source's ref, once per ref;
-- an import batch remembers which external CV source it came from. Idempotent.
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source_ref text;
CREATE UNIQUE INDEX IF NOT EXISTS jobs_source_ref_once ON jobs(source_ref) WHERE source_ref IS NOT NULL;
ALTER TABLE runs ADD COLUMN IF NOT EXISTS source text;  -- upload | jobboard | agency | mailbox ...; NULL = before this migration
