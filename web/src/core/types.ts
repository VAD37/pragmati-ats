import type { GuestExtra, GuestLayout, GuestProfileExtra } from './types.guest';

export type Band = 'A' | 'B' | 'C' | 'D';
export type Verdict = 'met' | 'partial' | 'not_found' | string;

export interface TenantUIConfig {
  shellLayout: 'rail' | 'topnav';
  density: 'compact' | 'comfortable';
  showCoreHcmChrome: boolean;
  showSharedCoreNav?: boolean;
  showRecruiterFinOpsPopups: boolean;
  terminology: Record<string, string>;
  brand: { productName: string; wordmark?: string };
  guestActions: string[];
  hcmModules?: string[];
  /** Capability flag: the people are engineers staffed from a bench (Engineer column, Bench tag). Absent means candidates and an Internal tag. */
  benchStaffing?: boolean;
  /** The other demo tenant, shown as a guide link when set. */
  sibling?: { name: string; url: string };
}
export interface TenantConfig {
  pilot?: boolean;
  upload_limits?: { max_files: number; max_bytes: number };
  theme: string | null;
  tenant_mode: 'with_hcm' | 'standalone';
  ui: TenantUIConfig;
  cost: {
    cold_batch_modal_usd: number | null;
    recruiter_cost_per_hour_usd?: number;
    build_vs_buy?: Record<string, number | string>;
  };
  roles: string[];
  role_labels?: Record<string, string>;
  guest: { default_hours?: number; always_blind: boolean; wordmark_header?: boolean; reason_min: Record<string, number>; ref_prefix?: string; reviewers?: { audience: string; email: string }[]; layout?: GuestLayout };
  permissions: { show_cost?: string[]; submittal_status?: string[] };
  adapters: string[];
  intake?: { enabled: boolean; source_label: string };
  /** The tenant's job source (HCM requisitions, ERP demands): `Import from {name}`. Absent = no import button. */
  job_source?: { name: string | null } | null;
  /** Optional: absent means the second check is offered; the server answers 404 when a tenant has it off. */
  second_pass?: { enabled: boolean; label?: string; model?: string; max_cvs?: number };
  /** What the steps after the answers take (core/ats_core/steps.py): the approve and hold answers, and the offer field. */
  hire_steps?: { reserve_on_interview?: boolean; required_reviewers?: string[]; approve: string; hold: string | null; offer: { field: 'amount' | 'start_date'; currency?: string; period?: string } };
}
export type DegradedCause = 'kill_switch' | 'provider_limit' | 'tenant_budget' | 'slow_ai';
export interface Ticket { id: string; status: string; opened_at: string; target_minutes: number }
export interface Degraded { cause: DegradedCause; since: string; ticket: Ticket | null; message_key?: string }
export interface Health { ok: boolean; tenant_theme: string | null; commit: string; ai_mode: string; ai_on?: boolean; fault?: string | null; degraded?: Degraded | null }
export interface AllowanceRequest { id: number | string; amount_usd: number; reason: string; status: 'pending' | 'approved' | 'declined' | string; note?: string | null; billing_line?: string; ticket: (Ticket & { last_update?: string | null }) | null }
export interface Allowance { month: string; spent_usd: number; cap_usd: number; requests: AllowanceRequest[]; warn_usd?: number | null; warned?: boolean; credited_usd?: number; credited_cap_usd?: number; max_request_usd?: number; max_month_usd?: number }
export interface HealthWindow { id?: string | number; cause: string; started_at: string; ended_at?: string | null; ticket?: Ticket | null; cvs_affected?: number; minutes?: number }
export interface HealthIncident { ref?: string; kind?: string; id?: string | null; status?: string; opened_at?: string; notes?: unknown }
export interface InspectorHealth {
  current: Partial<Degraded> | null;
  windows: HealthWindow[]; incidents: HealthIncident[];
  degraded_minutes: number | null; fallback_share: number | null; keyword_sent_share: number | null;
}
export interface Session { role: string; roles: string[]; pilot?: boolean; ops_roles?: string[]; ops_configured?: boolean; pod?: string | null; pod_roles?: string[]; pods?: { id: string; name: string }[] }
export type UploadSource = 'external_direct' | 'external_agency' | 'internal_bench';
export interface DeadLetter { id: number; kind: string; port: string; attempts: number; last_error: string | null; created_at: string; candidate_id: string | null }
/** GET /api/jobs (docs/ux/v2-api.md). A missing optional field counts as 0. `decided` = people every reviewer answered whose next step is still due (Home rule 2b). */
/** A person another pod holds, as this viewer sees it (v2-api "Locks"). `blocks`: cannot be sent or moved on here. Never names the pod. */
export interface Lock { status: 'SOFT_LOCKED' | 'HARD_LOCKED' | 'PLACED' | string; message: string; blocks?: boolean }
export interface JobSummary {
  id: string; title: string; unit: string;
  /** The client pod the job belongs to (tenants with pods); null when none. */
  pod_id?: string | null; confidentiality?: string; demo_batch_size?: number; cv_count: number; band_counts: Record<Band, number>;
  created_at?: string; created_by?: string | null; flagged_open?: number; sent?: number; answered?: number; pool_ranked?: boolean; decided?: number; placed?: number;
  /** people still waiting on a live reviewer; sent shortlists with anyone still waiting (real API; the mock may leave them out) */
  awaiting?: number; waiting_shortlists?: number;
  /** Ref in the tenant's job source when the job was imported (requisition, demand). */
  source_ref?: string | null;
}
export interface Job { id: string; title: string; unit: string; criteria: { must_haves?: { id: string; text: string }[]; [k: string]: unknown }; confirmed: boolean; source_ref?: string | null }

export type FindingKind = 'prompt_injection' | 'hidden_text' | 'keyword_block' | 'skills_only' | 'jd_echo' | 'years_inconsistent' | 'forged_reply' | 'ai_unassessed' | 'truncated';
export interface Finding { kind: FindingKind | string; label: string; line_refs: string[]; action: string }
export interface IntegrityReview { decision: 'confirmed' | 'cleared'; by: string; at: string; note?: string | null }
export interface Integrity { status: 'clear' | 'flagged'; findings: Finding[]; reviewed?: IntegrityReview | null; review_scope?: string }
export interface IntegrityRow { cv_id: string; display_name: string; score: number; band: Band; status: 'clear' | 'flagged'; findings: Finding[]; reviewed?: IntegrityReview | null }
export interface IntegrityReport { flagged: IntegrityRow[]; cleared: number; reviewed: number }
export interface SecondReason { text: string; kind?: string; verdict?: Verdict; line_ids?: string[]; line_refs?: string[] }
export interface SecondPass {
  status: 'none' | 'pending' | 'done' | 'unavailable'; model?: string; label?: string; score?: number; band?: Band; delta?: number; disagrees?: boolean;
  reasons?: (SecondReason | string)[]; integrity?: Integrity; cost_usd?: number; cached?: boolean; at?: string; unavailable_reason?: 'ai_off' | 'budget' | 'ai_quota' | 'ai_error' | string;
  unavailable_label?: string;
}
export interface SecondPassEstimate {
  run_id?: string; n: number; cached?: number; cold?: number; cache_only?: boolean; estimate_usd: number; already_done?: number;
  todo_cv_ids?: (string | number)[]; cached_cv_ids?: (string | number)[];
}
export interface CheckReason { cv_id: string; display_name: string; kind: string; label: string; source: 'first_pass' | 'second_pass' }
export interface ShortlistCheck { status: 'passed' | 'pending' | 'failed' | 'unavailable'; reasons: CheckReason[] }
export interface PullResult { run_id: string | number | null; received: number; already_ingested: number }

export interface Row {
  cv_id: string; candidate_id: string; display_name: string; alias?: string | null; score: number; band: Band; bucket: string; reason: string;
  must_haves: Verdict[]; screened_by: 'ai' | 'rules_only' | 'needs_person' | string;
  fallback_reason?: 'ai_off' | 'ai_timeout' | 'ai_error' | 'ai_quota' | 'budget' | 'low_confidence' | 'refusal' | 'no_text' | null; flags: string[]; keyword_only?: boolean;
  years_check?: { claimed: number; dated: number } | null; duplicate_note?: string | null;
  ref?: string; answer?: GuestAnswer | null; held?: boolean; held_reason?: string | null; withdrawn?: { at: string | null; reason: string } | null;
  source_type: string; ingest: 'complete' | 'partial' | 'failed' | 'needs_ocr' | string;
  fit?: number | null; fit_reason?: string; fit_capped?: 'gaming_flag' | 'no_evidence' | null; checklist_score?: number | null;
  integrity?: Integrity; second_pass?: SecondPass;
  lock?: Lock; overridden_band?: Band; original_band?: Band; override?: { band: Band; reason: string; by_role: string; note: string };
}
export interface Weights { must_haves: number; years: number; skills: number; nice: number }
export interface Ranked { rows: Row[]; weights: Weights; sort_by?: 'fit' | 'checklist'; cost_usd: number; cached: boolean; rule_version: string; bench_count?: number }
export interface Estimate { confirmation?: string; manual_files?: number; cached_files?: number; skipped?: { file: string; reason: string }[]; run_limit_usd?: number; est_cost_usd: number; cold: boolean; modal: boolean; cold_files?: number; n_files?: number; ceiling_usd?: number | null }
export interface RunItem { item_id?: number; cv_id: string; filename: string; stage: 'queued' | 'parsed' | 'redacted' | 'scored' | 'failed'; ingest: string; keyword_only?: boolean }
export interface Run {
  id: string; status: 'queued' | 'running' | 'done' | 'partial'; total: number; done: number; cost_usd: number; items: RunItem[];
  flagged?: number; cached?: number; fresh?: number; fallbacks?: number; pii_masked?: number; injection_flagged?: number;
}

export interface Span { line_id: string; quote: string }
export interface ScorePart { part: string; points: number; max: number; evidence: Span[]; detail: string }
export interface MustHave { id: string; text: string; verdict: Verdict; line_ids: string[] }
export interface Score { score: number; band: Band; bucket: string; reason: string; rule_version: string; parts: ScorePart[]; must_haves: MustHave[]; screened_by: string;
  sort_by?: 'fit' | 'checklist'; fit?: number | null; fit_reason?: string; fit_evidence?: Span[]; fit_capped?: 'gaming_flag' | 'no_evidence' | null; checklist_score?: number | null }
export interface Line { id: string; text: string }
export interface Evidence {
  cv_id: string; job_id: string; candidate_id?: number | null; display_name: string; alias?: string | null; score: Score;
  extraction: { screened_by: string; model: string | null; cache_hit: boolean; cost_usd: number; fallback_reason: string | null; prompt_version?: string | null; prompt_hash?: string | null };
  /** Hash of the stored file, when the API sends one (it does not yet). */
  raw_sha256?: string | null;
  lines: Line[]; masked_lines: Line[]; pii_counts: Record<string, number>; flags: string[];
  integrity?: Integrity; second_pass?: SecondPass;
  original_band: Band; overridden_band: Band | null; injection_span?: string | null;
  override?: { band: Band; reason: string | null; by_role: string; at: string } | null;
  /** Parse state and its facts (v2-api "Position and ingest facts"). */
  ingest?: 'complete' | 'partial' | 'failed' | 'needs_ocr' | string;
  ingest_facts?: { pages_parsed: number; pages_total: number; chars: number; status: string };
  /** The original file as received (v2-api "Original file (ux2-file)"). `available: false` alone when none is stored or the role may not open it. */
  file?: { available: boolean; mime?: string; size?: number; name?: string };
  /** Standalone-tenant signals, when true. `codility` and `english` are not in the API doc yet (mock only). */
  lock?: Lock | null; bench_rolloff_date?: string; agency?: string; owned_until?: string;
  codility?: { pass: boolean; score?: number; age_days?: number }; english?: string;
}
export interface ErasureReceipt { receipt: string; candidate_ref: string; erased_at: string; erased_by: string; record_sha256: string; n_docs: number }
export interface GuestAnswer { action: string; reason: string | null; at: string }
export interface Shortlist { id: string; job_id: string; items: Row[]; check?: ShortlistCheck; second_pass?: { run_id: string; pending: number }; links?: Link[]; answers?: (GuestAnswer & { ref: string })[] }
export interface Link { id: string; url: string; token: string; expires_at: string; blind: boolean; status: string; notices?: SendNotice[] }
export interface NeedsConfirm { needs_confirm: true; keyword_only_count: number }
export interface SendNotice { kind: 'budget' | 'sync_locked' | string; slots_free?: number | null; reason?: string | null; window_hours?: number }
export interface GuestProfile extends GuestProfileExtra {
  held?: boolean; held_text?: string; held_reason?: string; keyword_only?: boolean; band_note?: string; withdrawn?: boolean;
  ref: string; score: number | null; band: Band | null; reason: string; flags?: string[]; evidence: ScorePart[] | { parts: ScorePart[] };
  removed: Record<string, number>; residual_pii_scan: string;
}
export interface Guest extends GuestExtra {
  job_title: string; unit?: string; expires_at: string; blind: boolean; actions: string[]; profiles: GuestProfile[];
  compliance: { masked_fields: string[]; pii_tokens_masked_count: number };
  disclosure?: { keyword_only_count: number; text_key: string } | null;
}
export interface InspectorEvent {
  id: number; ts: string; name: string; props: Record<string, unknown>; metric?: string | null;
  summary?: string; cost_usd?: number | null; level?: 'info' | 'cost' | 'warn' | 'guard'; cached?: boolean; actor?: string; run_id?: string | null; cv_id?: string | null;
}
export interface InspectorRun { run_id: string; cvs: number; cache_hits: number; ai_calls: number; cost_usd: number; duration_s: number; status?: string }
export interface AiCall { model: string; tokens_in: number; tokens_out: number; cost_usd: number; latency_ms: number; cache_hit: boolean; cv_id?: string | null }
export interface Metrics {
  time_to_shortlist_s: number | null; time_to_decision_s?: number | null; cache_hit_rate: number | null; cost_per_run_usd: number | null;
  cost_per_eval_cached_usd?: number | null; cost_per_cv_cold_usd?: number | null; cost_per_eval_blended_usd?: number | null; cost_per_cv_measured_usd?: number | null; cold_calls?: number; shortlists_sent?: number; guardrail_catch_rate: number | null; guardrail_caught?: number; guardrail_seeded?: number; override_rate: number | null;
  budget: { spent_usd: number; cap_usd: number }; roi: { minutes_saved: number; usd_saved: number; assumption?: boolean; minutes_assumption?: boolean; rate_assumption?: boolean; rate_usd_per_hour?: number; build_vs_buy?: Record<string, number | string> };
  ai_on?: boolean; fault?: string | null;
}
export interface Manifest { axes: { axis: string; core_pct: number; adapter_pct: number; config_pct: number }[]; total_core_pct: number; units: { path: string; axis: string; class: 'core' | 'adapter' | 'config' }[] }
