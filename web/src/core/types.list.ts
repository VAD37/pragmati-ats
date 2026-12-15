// Types for the list screen group (RankedList, Add CVs drawer). Additive fields from docs/ux/v2-api.md; every one is optional.
import type { Job, Ranked, Row, RunItem } from './types';

export interface IngestFacts { pages_parsed: number; pages_total: number; chars: number; status: 'complete' | 'partial' | 'failed' | 'needs_ocr' | string }
export interface ListRow extends Row {
  ingest_facts?: IngestFacts;
  bench_rolloff_date?: string;
  agency?: string;
  owned_until?: string;
  /** Silico quality signal (SIL 4.4), when the adapter sends it. */
  codility?: { score: number; days_ago?: number } | null;
}
export interface ListRanked extends Omit<Ranked, 'rows'> { rows: ListRow[] }
export interface ListJob extends Job { position?: { id: string; free: number; slots: number } }
/** POST /api/jobs/{id}/score-pool. run_id is null when nothing is left to rank. */
export interface PoolRun { run_id: string | number | null; n: number; already: number; est_cost_usd: number }
/** A per-CV line of a run. `owned_until` marks an agency-owned duplicate (SIL 4.5). */
export interface ListRunItem extends RunItem { owned_until?: string }
/** How the Add CVs drawer starts. */
export type AddStart =
  | { kind: 'upload' }
  | { kind: 'files'; files: File[] }
  | { kind: 'pull' }
  | { kind: 'demo' }
  | { kind: 'run'; runId: string };
