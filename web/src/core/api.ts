import type {
  AiCall, Allowance, AllowanceRequest, Estimate, InspectorHealth, NeedsConfirm, Evidence, InspectorRun, Guest, Health, InspectorEvent, Job, JobSummary, Link, Manifest, Metrics, Ranked, Run,
  Session, Shortlist, TenantConfig, Row, UploadSource, DeadLetter, ErasureReceipt, IntegrityReport, PullResult, SecondPassEstimate, ShortlistCheck,
} from './types';
import type { FlowShortlist } from './types.flow';

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export const MOCK = import.meta.env.VITE_MOCK === '1';

async function req<T>(method: string, path: string, body?: unknown, files?: File[]): Promise<T> {
  if (MOCK) {
    const m = await import('../mock');
    return m.handle(method, path, body, files) as Promise<T>;
  }
  const init: RequestInit = { method, credentials: 'include', headers: {} };
  if (files) {
    const fd = new FormData();
    files.forEach((f) => fd.append('files[]', f));
    if (body && typeof body === 'object') Object.entries(body as Record<string, string>).forEach(([k, v]) => v && fd.append(k, v));
    init.body = fd;
  } else if (body !== undefined) {
    (init.headers as Record<string, string>)['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  const res = await fetch(path, init);
  if (!res.ok) throw new ApiError(res.status, (await res.text().catch(() => '')) || res.statusText);
  const text = await res.text();
  return (text ? JSON.parse(text) : {}) as T;
}
export const get = <T>(p: string) => req<T>('GET', p);
export const post = <T>(p: string, b?: unknown) => req<T>('POST', p, b ?? {});
/** Raw request, for per-group api files (`api.<group>.ts`) that add their own calls. */
export const request = req;

export interface RankedQuery { w_must?: number; w_years?: number; w_skills?: number; w_nice?: number; band?: string; min_score?: number; q?: string; include_bench?: boolean }
function qs(o: object): string {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== '' && v !== null) p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : '';
}

export const api = {
  tenant: () => get<TenantConfig>('/api/tenant'),
  health: () => get<Health>('/api/health'),
  session: () => get<Session>('/api/session'),
  setRole: (role: string, pod?: string) => post<Session>('/api/session', { role, ...(pod ? { pod } : {}) }),
  jobs: () => get<JobSummary[]>('/api/jobs'),
  job: (id: string) => get<Job>(`/api/jobs/${id}`),
  ranked: (id: string, q: RankedQuery = {}) => get<Ranked>(`/api/jobs/${id}/ranked${qs(q)}`),
  estimate: (id: string, n_files: number, demo_batch = false) => post<Estimate>(`/api/jobs/${id}/estimate`, demo_batch ? { demo_batch: true } : { n_files }),
  previewUpload: (id: string, files: File[], source?: { source_type: UploadSource; agency?: string }) =>
    req<Estimate>('POST', `/api/jobs/${id}/cvs?dry_run=true`, source, files),
  upload: (id: string, files: File[], source?: { source_type: UploadSource; agency?: string }, confirm_spend?: string) => req<{ run_id: string }>('POST', `/api/jobs/${id}/cvs`, { ...source, confirm_spend }, files),
  pullIntake: (id: string) => post<PullResult>(`/api/jobs/${id}/intake/pull`),
  integrity: (id: string) => get<IntegrityReport>(`/api/jobs/${id}/integrity`),
  reviewIntegrity: (cv: string, decision: 'confirmed' | 'cleared', note: string, reviewScope?: string) => post<{ ok?: boolean }>(`/api/cvs/${cv}/integrity/review`, { decision, note, review_scope: reviewScope }),
  deadLetters: () => get<{ max_attempts: number; items: DeadLetter[] }>('/api/inspector/outbox/dead'),
  retryDead: (id: number) => post<{ ok: boolean }>(`/api/inspector/outbox/${id}/retry`),
  demoBatch: (id: string, confirm_spend?: string) => post<{ run_id: string }>(`/api/jobs/${id}/demo-batch`, { confirm_spend }),
  run: (id: string) => get<Run>(`/api/runs/${id}`),
  evidence: (cv: string, job: string) => get<Evidence>(`/api/cvs/${cv}?job_id=${encodeURIComponent(job)}`),
  eraseCandidate: (id: number) => post<ErasureReceipt>(`/api/candidates/${id}/erase`),
  override: (cv: string, job_id: string, band: string, reason: string) => post<{ ok: boolean }>(`/api/cvs/${cv}/override`, { job_id, band, reason }),
  createShortlist: (job_id: string, cv_ids: string[], rationales?: Record<string, string>) => post<Shortlist>('/api/shortlists', { job_id, cv_ids, rationales }),
  shortlist: (id: string) => get<Shortlist>(`/api/shortlists/${id}`),
  createLink: (sid: string, expiry_hours: number, blind: boolean, confirm_keyword_only = false, confirm_unchecked = false) => post<Link>(`/api/shortlists/${sid}/links`, { expiry_hours, blind, ...(confirm_keyword_only ? { confirm_keyword_only: true } : {}), ...(confirm_unchecked ? { confirm_unchecked: true } : {}) }),
  removeFromShortlist: (sid: string, cv: string) => req<FlowShortlist>('DELETE', `/api/shortlists/${sid}/items/${encodeURIComponent(cv)}`),
  secondPass: (job: string, ids: string[], dry_run = false) => post<SecondPassEstimate>(`/api/jobs/${job}/second-pass`, {
    cv_ids: MOCK ? ids : ids.map(Number), ...(dry_run ? { dry_run: true } : {}),
  }),
  rescoreAi: (job: string) => post<{ run_id: string; n: number; est_cost_usd: number }>(`/api/jobs/${job}/rescore-ai`, { scope: 'fallback' }),
  allowance: () => get<Allowance>('/api/allowance'),
  requestAllowance: (amount_usd: number, reason: string) => post<AllowanceRequest>('/api/allowance/requests', { amount_usd, reason }),
  decideAllowance: (id: string | number, ok: boolean) => post<AllowanceRequest>(`/api/allowance/requests/${id}/${ok ? 'approve' : 'decline'}`),
  probe: () => post<{ ok?: boolean }>('/api/ai/probe'),
  postUpdate: (note: string) => post<{ ok: boolean }>('/api/ai/incidents/updates', { note }),
  inspectorHealth: () => get<InspectorHealth>('/api/inspector/health'),
  revokeLink: (id: string) => post<Link>(`/api/links/${id}/revoke`),
  guest: (token: string) => get<Guest>(`/api/guest/${token}`),
  guestAnswer: (token: string, ref: string, action: string, reason: string, revise = false) => post<{ ok: boolean }>(`/api/guest/${token}/answer`, revise ? { ref, action, reason, revise: true } : { ref, action, reason }),
  events: (after: number) => get<InspectorEvent[]>(`/api/inspector/events?after=${after}`),
  runs: () => get<InspectorRun[]>('/api/inspector/runs'),
  aiCalls: (run_id: string) => get<AiCall[]>(`/api/inspector/ai-calls?run_id=${encodeURIComponent(run_id)}`),
  metrics: () => get<Metrics>('/api/inspector/metrics'),
  kill: (ai_on: boolean, reason: string) => post<{ ai_on: boolean }>('/api/inspector/kill', { ai_on, reason }),
  fault: (fault: string | null) => post<{ fault: string | null }>('/api/inspector/fault', { fault }),
  manifest: () => get<Manifest>('/api/core/manifest'),
  reset: async () => {
    const start = await post<{ ok: boolean; running?: boolean }>('/api/admin/reset');
    if (!start.running && start.ok) return { ok: true };
    // A four-core demo node can take several minutes to restore the PDF pool.
    const deadline = Date.now() + 15 * 60_000;
    while (Date.now() < deadline) {
      const state = await get<{ running: boolean; ok: boolean }>('/api/admin/reset');
      if (!state.running) {
        if (state.ok) return { ok: true };
        throw new ApiError(500, 'Incomplete demo reset');
      }
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    throw new ApiError(504, 'Demo reset still running');
  },
  locks: (id: string) => get<{ status: string; message: string }>(`/api/candidates/${id}/locks`),
};
export type { Row };

/** Fire-and-forget UI telemetry. Never throws. */
export function fire(name: string, props: Record<string, unknown> = {}): void {
  void post('/api/events', { name, props }).catch(() => undefined);
}

/** A 409 from the link endpoint means "confirm keyword-only people first". Returns null for any other error. */
export function needsConfirm(e: unknown): NeedsConfirm | null {
  const status = (e as { status?: number }).status;
  if (status !== 409) return null;
  try {
    const j = JSON.parse(String((e as Error).message)) as { needs_confirm?: boolean; keyword_only_count?: number; detail?: { needs_confirm?: boolean; keyword_only_count?: number } };
    const d = j.detail ?? j;
    if (d.needs_confirm) return { needs_confirm: true, keyword_only_count: d.keyword_only_count ?? 0 };
  } catch { /* not JSON */ }
  return null;
}

/** What a 409 from POST /links says. Any field may be absent. */
export interface LinkBlock { needs_review?: boolean; pending?: boolean; needs_confirm_unchecked?: boolean; n?: number; check?: ShortlistCheck; reason?: string; cv_ids?: (string | number)[] }
export function linkBlock(e: unknown): LinkBlock | null {
  if ((e as { status?: number }).status !== 409) return null;
  try {
    const j = JSON.parse(String((e as Error).message)) as LinkBlock & { detail?: LinkBlock };
    const d = j.detail && typeof j.detail === 'object' ? j.detail : j;
    return d.needs_review || d.pending || d.needs_confirm_unchecked || d.reason === 'locked' || d.reason === 'rationale_required' ? d : null;
  } catch { return null; }
}
