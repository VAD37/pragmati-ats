// Mock for the hand-off screen (GET /api/handoffs, POST /api/handoffs/{id}/retry), same shape as core/ats_core/handoff.py.
// Two seeded rows per tenant (one sent, one failed, so Retry shows) plus every person placed in this session.
import type { Handoff, HandoffPage } from '../core/types.handoff';

type Tenant = 'default' | 'silico';
export interface Placed { id: number; who: string; job_id: string; job_title: string; placed_at: number; held: boolean }

const SYS: Record<Tenant, { system: string; source: string; receipt: string; fault: string }> = {
  default: { system: 'VN-PaySync', source: 'PeopleCore', receipt: 'PS', fault: 'payroll_lock' },
  silico: { system: 'Bench ERP', source: 'ERP', receipt: 'ERP-PL', fault: 'erp_lock' },
};
const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();
const SEED: Record<Tenant, Omit<Handoff, 'system' | 'at'>[]> = {
  default: [
    { id: 9001, submittal_id: 9001, candidate_id: 41, who: 'Trần Minh Khoa', job_id: 'cb-ccm', job_title: 'Corporate Credit Manager', pod_id: null, position_ref: 'REQ-2026-0412', person_ref: 'CAND-41', state: 'sent', attempts: 1, ref: 'PS-0001', error: null },
    { id: 9002, submittal_id: 9002, candidate_id: 44, who: 'Lê Thu Hà', job_id: 'cb-teller', job_title: 'Branch Teller – Mekong Delta', pod_id: null, position_ref: 'cb-teller', person_ref: 'CAND-44', state: 'failed', attempts: 13, ref: null, error: 'http 503' },
  ],
  silico: [
    { id: 9001, submittal_id: 9001, candidate_id: 27, who: 'Engineer #27', job_id: 'si-java', job_title: 'Senior Backend Engineer (Java/Spring)', pod_id: 'pod-us', position_ref: 'DMD-2026-118', person_ref: 'ENG-1027', state: 'sent', attempts: 1, ref: 'ERP-PL-0001', error: null },
    { id: 9002, submittal_id: 9002, candidate_id: 31, who: 'Engineer #31', job_id: 'si-go', job_title: 'Go/Kubernetes Platform Engineer', pod_id: 'pod-eu', position_ref: 'si-go', person_ref: 'CAND-31', state: 'failed', attempts: 13, ref: null, error: 'http 503' },
  ],
};
const retried = new Set<number>();
export function resetHandoffs() { retried.clear(); }

export function handoffMock(t: Tenant, method: string, pathname: string, fault: string | null, placed: Placed[]): unknown {
  const s = SYS[t];
  const locked = fault === s.fault;
  const rows = (): Handoff[] => {
    const live: Handoff[] = placed.map((p, i) => {
      const held = p.held && locked;
      const sent = !held && Date.now() - p.placed_at > 1000;
      return { id: 9100 + p.id, submittal_id: p.id, candidate_id: p.id, who: p.who, job_id: p.job_id, job_title: p.job_title, pod_id: null, position_ref: p.job_id,
        person_ref: `CAND-${p.id}`, system: s.system, state: held ? 'held' : sent ? 'sent' : 'queued', attempts: held ? 1 : p.held ? 2 : sent ? 1 : 0,
        at: new Date(p.placed_at).toISOString(), ref: sent ? `${s.receipt}-${String(i + 2).padStart(4, '0')}` : null, error: held ? 'http 423' : null };
    });
    const seed = SEED[t].map((r, i): Handoff => (retried.has(r.id) ? { ...r, state: 'sent', attempts: 1, ref: `${s.receipt}-${String(90 + i).padStart(4, '0')}`, error: null, system: s.system, at: ago(0) }
      : { ...r, system: s.system, at: ago(r.state === 'sent' ? 180 : 45) }));
    return [...live.reverse(), ...seed];
  };
  const m = /^\/api\/handoffs\/(\d+)\/retry$/.exec(pathname);
  if (m && method === 'POST') {
    const r = rows().find((x) => x.id === Number(m[1]));
    if (!r) throw Object.assign(new Error(JSON.stringify({ detail: 'hand-off not found' })), { status: 404 });
    if (r.state !== 'failed') throw Object.assign(new Error(JSON.stringify({ detail: 'not failed' })), { status: 409 });
    retried.add(r.id);
    return rows().find((x) => x.id === r.id);
  }
  const items = rows();
  const counts = { sent: 0, held: 0, failed: 0, queued: 0 };
  items.forEach((i) => { counts[i.state] += 1; });
  const page: HandoffPage = { system: s.system, source: s.source, locked, counts, items };
  return page;
}
