// Types for the jobs screen group (Home, New job). Shapes follow docs/ux/v2-api.md word for word.
export interface CriterionDraft { id: string; text: string; keywords: string[] }
export interface Criteria {
  title: string;
  role_family: string;
  required_years: number;
  must_haves: CriterionDraft[];
  skills: string[];
  nice_to_haves: CriterionDraft[];
}
export type DraftSource = 'ai' | 'keywords' | 'similar';
export interface Draft {
  title: string;
  unit: string | null;
  criteria: Criteria;
  source: DraftSource;
  similar_job_id: string | null;
  cost_usd: number;
  masked: number;
  fallback_reason: string | null;
  /** CVs `score-pool` would rank for a new job. Optional: the UI shows `{n} CVs in pool` only when the server sends it. */
  pool_size?: number;
}
export interface SampleJd { title: string; unit: string; text: string }
export interface NewJobBody { title: string; unit?: string | null; criteria: Criteria; jd_text?: string; source_ref?: string }
export interface CreatedJob { id: string; title: string; unit: string | null; source_ref?: string | null }
/** 202 with a run to poll, or 200 with run_id null when nothing is left to rank. */
export interface ScorePool { run_id: string | number | null; n: number; already?: number; est_cost_usd?: number }
/** 422 from POST /api/jobs. */
export interface Refusal { detail: string; reasons: string[] }
/** An open item in the tenant's job source (HCM requisition, ERP demand). GET /api/job-source. */
export interface SourceBudget { amount: number; currency: string; period?: string }
export interface SourceItem {
  ref: string; title: string; unit: string; headcount: number; budget?: SourceBudget | null; opened_at?: string | null; start_date?: string | null;
  hiring_manager?: string | null; imported_job_id: string | null;
}
export interface SourceList { name: string; items: SourceItem[] }
export interface SourceItemFull extends SourceItem { text: string; name: string }
