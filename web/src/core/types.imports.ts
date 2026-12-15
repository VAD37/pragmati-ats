// Types for bulk CV import (docs/ux/v2-api.md "Imports"): the job's CV sources and its recent batches.
export type ImportKey = 'upload' | 'jobboard' | 'agency' | 'mailbox' | (string & {});
/** GET /api/jobs/{id}/import-sources. `waiting` is null for upload (nothing waits). */
export interface ImportSource { key: ImportKey; label: string; waiting: number | null; last_pull_at: string | null }
/** POST /api/jobs/{id}/import: 202 with a batch, or 200 with batch_id null when nothing waits. */
export interface ImportStarted { batch_id: string | number | null; n: number; source: ImportKey }
/** GET /api/jobs/{id}/batches: one row per batch (a run), newest first. */
export interface Batch {
  id: string | number; source: ImportKey; label: string; status: string; started_at: string; finished_at: string | null;
  total: number; done: number; scored: number; duplicates: number; no_text: number; flagged: number; failed: number; keyword?: number; cost_usd: number;
}
