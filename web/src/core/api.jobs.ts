// API calls of the jobs screen group (Home, New job). Shapes: docs/ux/v2-api.md.
import { get, post } from './api';
import type { Job } from './types';
import type { CreatedJob, Draft, NewJobBody, Refusal, SampleJd, ScorePool, SourceItemFull, SourceList } from './types.jobs';
import { POD_KEY } from './state';
const pickedPod = (): string | null => { try { return localStorage.getItem(POD_KEY); } catch { return null; } };

export const jobsApi = {
  sampleJd: () => get<SampleJd>('/api/jobs/sample-jd'),
  draft: (text: string) => post<Draft>('/api/jobs/draft', { text }),
  /** Contract S1: a demand made while the pod control names a pod lands in that pod (the server ignores it for a pod lead). */
  create: (body: NewJobBody) => post<CreatedJob>('/api/jobs', { ...body, ...(pickedPod() ? { pod_id: pickedPod() } : {}) }),
  scorePool: (id: string) => post<ScorePool>(`/api/jobs/${encodeURIComponent(id)}/score-pool`),
  job: (id: string) => get<Job>(`/api/jobs/${encodeURIComponent(id)}`),
  source: () => get<SourceList>('/api/job-source'),
  sourceItem: (ref: string) => get<SourceItemFull>(`/api/job-source/${encodeURIComponent(ref)}`),
};

/** The 422 body of POST /api/jobs ({detail, reasons[]}), or null for any other error. */
export function refusal(e: unknown): Refusal | null {
  if ((e as { status?: number }).status !== 422) return null;
  try {
    const j = JSON.parse(String((e as Error).message)) as Partial<Refusal> & { detail?: unknown };
    const reasons = Array.isArray(j.reasons) ? j.reasons.map(String) : [];
    return { detail: typeof j.detail === 'string' ? j.detail : 'criteria refused', reasons };
  } catch { return { detail: 'criteria refused', reasons: [] }; }
}

export type ReasonSlot = { list: 'must_haves' | 'nice_to_haves'; index: number } | { field: 'title' | 'required_years' | 'must_haves' | 'form' };
/** Where a server reason belongs: a criterion line, a field, or the form. The text shown is the server's own. */
export function placeReason(reason: string): { slot: ReasonSlot; text: string } {
  const text = reason.replace(/^criterion\s+/i, '');
  const line = /(must_haves|nice_to_haves)\[(\d+)\]/.exec(reason);
  if (line) return { slot: { list: line[1] as 'must_haves' | 'nice_to_haves', index: Number(line[2]) }, text: text.replace(/^(must_haves|nice_to_haves)\[\d+\](\.\w+)?:\s*/, '') };
  if (/required_years|\byears\b/i.test(reason)) return { slot: { field: 'required_years' }, text };
  if (/must[-_ ]haves?/i.test(reason)) return { slot: { field: 'must_haves' }, text };
  if (/\btitle\b/i.test(reason)) return { slot: { field: 'title' }, text };
  return { slot: { field: 'form' }, text };
}

/** The route the job page reads to show the rank run (builder L): /jobs/{id}?run={run_id}. */
export const jobPath = (id: string, run?: string | number | null) => `/jobs/${encodeURIComponent(id)}${run == null ? '' : `?run=${encodeURIComponent(String(run))}`}`;
