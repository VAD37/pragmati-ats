// Mock of the jobs endpoints (docs/ux/v2-api.md): list, sample JD, draft, create, score-pool. Owned by the jobs group.
// index.ts calls jobsMock() first and passes what it owns (the pool rows, runs, events) through JobsCtx.
import type { Band, Job, JobSummary, Ranked, Row } from '../core/types';
import type { Criteria, CriterionDraft, Draft, SampleJd } from '../core/types.jobs';
import { claimRef, refOfJob, resetJobSource, sourceItem, sourceList } from './jobSource';

type Tenant = 'default' | 'silico';
export interface JobsCtx {
  tenant: Tenant;
  role: string;
  /** False when the kill switch, a provider limit or the budget holds AI back. */
  aiOn: boolean;
  /** The tenant's CV pool, ranked with the queried weights (index.ts owns it; it logs list.filtered). */
  ranked: (q: URLSearchParams) => Ranked;
  /** The same pool with default weights and no event, for counts. */
  pool: () => Row[];
  startRun: (total: number) => string;
  runDone: (runId: string) => boolean;
  /** Live numbers for job-1: candidates on a live link, guest answers received, CVs with a reviewed finding. */
  live: () => { sent: number; answered: number; reviewed: string[] };
  emit: (name: string, props?: Record<string, unknown>, metric?: string | null) => void;
}

interface MockJob {
  id: string; title: string; unit: string; created_at: string; created_by: string | null;
  /** Which pool rows this job holds: 'all', 'none', or every row whose pool index passes the test. */
  pool: 'all' | 'none' | ((i: number) => boolean);
  sent?: number; answered?: number; decided?: number; placed?: number;
  criteria?: Criteria; runId?: string;
}

const day = (d: number, h = 8) => `2026-12-${String(d).padStart(2, '0')}T${String(h).padStart(2, '0')}:00:00+00:00`;
/** Seeded jobs. Titles and units of the 2nd to 4th come from fixtures/carbon.py and fixtures/silico.py JOBS. Between them they show every Home rule. */
const SEEDED: Record<Tenant, MockJob[]> = {
  default: [
    { id: 'job-1', title: 'Credit Director', unit: 'Hanoi Central Branch', created_at: day(14), created_by: null, pool: 'all' },
    { id: 'cb-ccm', title: 'Corporate Credit Manager', unit: 'Corporate Banking – Credit', created_at: day(11), created_by: null, pool: (i) => i % 3 !== 1, sent: 3, answered: 2 },
    { id: 'cb-teller', title: 'Branch Teller – Mekong Delta', unit: 'Retail Branches – Mekong Delta', created_at: day(12), created_by: null, pool: (i) => i < 4 || i === 8 },
    { id: 'cb-cro', title: 'Chief Risk Officer replacement', unit: 'Executive Office', created_at: day(8), created_by: null, pool: (i) => i < 3, sent: 2, answered: 2, decided: 2, placed: 0 },
    { id: 'cb-sme-analyst', title: 'SME Credit Analyst', unit: 'Hanoi Central Branch', created_at: day(13), created_by: 'recruiter', pool: 'none' },
  ],
  silico: [
    { id: 'job-1', title: 'Senior Go/K8s Engineers', unit: 'US FinTech Pod', created_at: day(14), created_by: null, pool: 'all' },
    { id: 'si-java', title: 'Senior Backend Engineer (Java/Spring)', unit: 'US FinTech Pod', created_at: day(11), created_by: null, pool: (i) => i % 3 !== 1, sent: 3, answered: 2 },
    { id: 'si-go', title: 'Go/Kubernetes Platform Engineer', unit: 'EU Retail Pod', created_at: day(12), created_by: null, pool: (i) => i < 4 || i === 6 },
    { id: 'si-sre-us', title: 'Site Reliability Engineer (Kubernetes)', unit: 'US FinTech Pod', created_at: day(8), created_by: null, pool: (i) => i < 3, sent: 2, answered: 2, decided: 2, placed: 0 },
    { id: 'si-qa', title: 'QA Automation Engineer', unit: 'EU Retail Pod', created_at: day(13), created_by: 'recruiter', pool: 'none' },
    // Four more client pods, so Home and the talent pool show the spread of a shared bench (mock/pool.ts). Each is sent and awaiting an answer: no extra Needs-you line.
    { id: 'si-fhir', title: 'Python Backend Engineer (FHIR)', unit: 'US Health Pod', created_at: day(10), created_by: null, pool: (i) => i % 2 === 0, sent: 2, answered: 0 },
    { id: 'si-rn', title: 'React Native Engineer', unit: 'US Health Pod', created_at: day(6), created_by: null, pool: (i) => i > 1, sent: 2, answered: 0 },
    { id: 'si-kafka', title: 'Data Engineer (Kafka/Spark)', unit: 'APAC Logistics Pod', created_at: day(9), created_by: null, pool: (i) => i !== 2, sent: 3, answered: 0 },
    { id: 'si-game', title: 'Game Backend Engineer (Go)', unit: 'Nordic Gaming Pod', created_at: day(7), created_by: null, pool: (i) => i < 5, sent: 2, answered: 0 },
    { id: 'si-claims', title: 'Java Engineer, Claims Platform', unit: 'UK Insurance Pod', created_at: day(5), created_by: null, pool: (i) => i % 2 === 1, sent: 1, answered: 0 },
    { id: 'si-ins-fe', title: 'Frontend Engineer (React)', unit: 'UK Insurance Pod', created_at: day(4), created_by: null, pool: (i) => i < 4, sent: 2, answered: 0 },
  ],
};
/** The seeded jobs as the pool mock sees them: id, title and pod (unit). */
export const seededJobs = (t: Tenant): { id: string; title: string; unit: string; ranked: boolean }[] => SEEDED[t].map((j) => ({ id: j.id, title: j.title, unit: j.unit, ranked: j.pool !== 'none' }));
const created: Record<Tenant, MockJob[]> = { default: [], silico: [] };
/** Demo reset: jobs created live go away (contract C10). */
export function resetJobs(): void { created.default = []; created.silico = []; resetJobSource(); }

const SAMPLE: Record<Tenant, SampleJd> = {
  default: {
    title: 'SME Relationship Manager', unit: 'SME Banking, Ho Chi Minh City Branch',
    text: [
      'SME Relationship Manager', 'SME Banking, Ho Chi Minh City Branch', '',
      'Requirements',
      '- 5+ years in SME or corporate lending at a commercial bank',
      '- Credit analysis and cash-flow based loan structuring',
      '- Managed a loan portfolio above VND 200 billion',
      '- Working knowledge of SBV Circular 39 and Circular 11',
      '- Collateral appraisal and legal file review',
      '- Vietnamese and English, written and spoken',
      '',
      'Skills: credit analysis, financial statements, trade finance, CRM, Excel',
      '',
      'Nice to have',
      '- CFA Level I or FRM',
      '- Experience with supply-chain finance',
    ].join('\n'),
  },
  silico: {
    title: 'Senior Data Engineer, Payments Platform', unit: 'US FinTech Pod',
    text: [
      'Senior Data Engineer, Payments Platform', 'US FinTech Pod', '',
      'Requirements',
      '- 6+ years building data pipelines in production',
      '- Python and SQL at scale, with tested code',
      '- Spark or Flink streaming on Kafka topics',
      '- Data modelling for a warehouse such as Snowflake or BigQuery',
      '- Airflow or Dagster orchestration with on-call experience',
      '- English C1, daily work with a US client team',
      '',
      'Skills: python, sql, spark, kafka, airflow, dbt, aws',
      '',
      'Nice to have',
      '- Payments or ledger domain experience',
      '- Terraform and Kubernetes',
    ].join('\n'),
  },
};

const STOP = new Set('with from that this have will years year above such and the for our you your their into over under more than least work working experience knowledge strong good daily level based'.split(' '));
/** Keywords of one criterion: its first distinctive words, lower case. Deterministic. */
export function keywordsOf(text: string): string[] {
  const words = text.toLowerCase().replace(/[^a-z0-9+#./ -]/g, ' ').split(/[\s/]+/).map((w) => w.replace(/^[.-]+|[.,-]+$/g, '')).filter((w) => w.length > 2 && !STOP.has(w) && !/^\d+\+?$/.test(w));
  return [...new Set(words)].slice(0, 3);
}
const FAMILY: [RegExp, string][] = [
  [/credit|lending|loan|risk/i, 'credit'], [/teller|cashier/i, 'teller'], [/data engineer|pipeline|warehouse|spark/i, 'data'], [/kubernetes|devops|sre|reliability|platform/i, 'devops'],
  [/react|frontend/i, 'frontend'], [/qa|test automation/i, 'qa'], [/android|ios|mobile/i, 'mobile'], [/java|backend|golang|\bgo\b/i, 'backend'], [/manager|director|head of|chief/i, 'management'],
];

/** Deterministic stand-in for the drafting call: bullets become criteria, headings route them. 15 or more requirement lines give 15 must-haves. */
export function draftFrom(text: string, aiOn: boolean): Draft {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const bullet = /^([-*•–]|\d+[.)])\s+/;
  const title = (lines.find((l) => !bullet.test(l)) ?? 'New role').slice(0, 80);
  const second = lines[1] && !bullet.test(lines[1]) && lines[1].length <= 60 && !/:$|^requirements?$|^must/i.test(lines[1]) ? lines[1] : null;
  const must: string[] = []; const nice: string[] = []; let skills: string[] = [];
  let mode: 'must' | 'nice' = 'must';
  let masked = 0;
  for (const l of lines.slice(1)) {
    if (/@|\+?\d[\d ]{8,}|salary|lương|https?:\/\//i.test(l)) { masked++; continue; }
    const sk = /^(skills?|stack|tools?)\s*:\s*(.+)$/i.exec(l);
    if (sk) { skills = sk[2].split(/[,;]/).map((s) => s.trim().toLowerCase()).filter(Boolean); continue; }
    if (!bullet.test(l)) { if (/nice|prefer|bonus|plus|ưu tiên/i.test(l)) mode = 'nice'; else if (/require|must|qualif|yêu cầu/i.test(l)) mode = 'must'; continue; }
    (mode === 'nice' ? nice : must).push(l.replace(bullet, '').replace(/[.;]$/, ''));
  }
  if (must.length === 0) must.push(...lines.slice(1).filter((l) => l !== second && l.length > 12 && !/^(skills?|stack|tools?)\s*:/i.test(l)).slice(0, 8));
  if (must.length === 0) must.push(title);
  const item = (prefix: string) => (t: string, i: number): CriterionDraft => ({ id: `${prefix}${i + 1}`, text: t, keywords: keywordsOf(t) });
  const years = /(\d{1,2})\s*\+?\s*(years|yrs|năm)/i.exec(text);
  if (skills.length === 0) skills = [...new Set(must.flatMap(keywordsOf))].slice(0, 6);
  const criteria: Criteria = {
    title, role_family: FAMILY.find(([re]) => re.test(title))?.[1] ?? FAMILY.find(([re]) => re.test(text))?.[1] ?? 'other', required_years: years ? Math.min(40, Number(years[1])) : 3,
    must_haves: must.slice(0, 15).map(item('m')), skills, nice_to_haves: nice.slice(0, 8).map(item('n')),
  };
  return { title, unit: second, criteria, source: aiOn ? 'ai' : 'keywords', similar_job_id: null, cost_usd: aiOn ? 0.0021 : 0, masked, fallback_reason: aiOn ? null : 'ai_off' };
}

const PROTECTED: [RegExp, string][] = [
  [/\b(male|female|men|women|man|woman|nam|nữ)\b/i, 'gender'], [/\b(under|over|below|above)\s+\d{2}\b|\b(young|aged?)\b|\btuổi\b/i, 'age'],
  [/\b(married|single|unmarried)\b/i, 'marital status'], [/\b(religio\w*|catholic|buddhist|muslim)\b/i, 'religion'], [/\bpregnan\w*\b/i, 'pregnancy'],
];
/** The shape and protected-attribute checks of POST /api/jobs, in the server's reason format. */
export function refuseReasons(title: string, c: Partial<Criteria> | undefined): string[] {
  const out: string[] = [];
  if (!title.trim()) out.push('title: a title is required');
  const must = c?.must_haves ?? [];
  if (must.length === 0) out.push('criteria.must_haves: at least one must-have is required');
  if (must.length > 30) out.push(`criteria.must_haves: ${must.length} must-haves, the limit is 30`);
  const years = Number(c?.required_years ?? 0);
  if (!(years >= 0 && years <= 40)) out.push('criteria.required_years: must be between 0 and 40');
  const lint = (list: 'must_haves' | 'nice_to_haves') => (c?.[list] ?? []).forEach((m, i) => {
    if (!m.text?.trim()) { if (list === 'must_haves') out.push(`criterion ${list}[${i}].text: a must-have needs text`); return; }
    for (const [re, what] of PROTECTED) {
      const hit = re.exec(m.text);
      if (hit) { out.push(`criterion ${list}[${i}].text: "${m.text}" refers to ${what} ("${hit[0].toLowerCase()}"). A criterion must describe the work, not the person.`); break; }
    }
  });
  lint('must_haves'); lint('nice_to_haves');
  return out;
}

const fail = (status: number, body: unknown) => Object.assign(new Error(typeof body === 'string' ? body : JSON.stringify(body)), { status });
const slug = (s: string) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 36) || 'job';
const all = (t: Tenant) => [...SEEDED[t], ...created[t]];
/** Silico: a job's pod is its unit (contract S1); `us-fintech-pod`. Carbon has no pods. */
export const podIdOf = (t: Tenant, unit: string | null | undefined): string | null => (t === 'silico' && unit ? unit.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') : null);
export const jobPod = (t: Tenant, id: string): string | null => podIdOf(t, all(t).find((j) => j.id === id)?.unit);
/** The pods of the tenant, from the seeded jobs' units: the session's pod list. */
export const mockPods = (t: Tenant): { id: string; name: string }[] => (t === 'silico' ? [...new Set(SEEDED[t].map((j) => j.unit))].map((name) => ({ id: podIdOf(t, name) as string, name })) : []);

const isFlagged = (r: Row) => r.integrity?.status === 'flagged' || r.flags.includes('prompt_injection');
/** The rows a job holds, picked from `rows` (any weights); `base` is the default-order pool that fixes who belongs. */
function rowsOf(j: MockJob, c: JobsCtx, rows: Row[], base: Row[]): Row[] {
  if (j.pool === 'none' && !(j.runId && c.runDone(j.runId))) return [];
  if (typeof j.pool !== 'function') return rows;
  const order = base.filter((r) => !isFlagged(r)).map((r) => r.cv_id); // the flagged CV stays with job-1, so each seeded job shows a different Home rule
  const keep = j.pool;
  return rows.filter((r) => order.includes(r.cv_id) && keep(order.indexOf(r.cv_id)));
}
function summary(j: MockJob, c: JobsCtx, base: Row[]): JobSummary {
  const rows = rowsOf(j, c, base, base);
  const band_counts: Record<Band, number> = { A: 0, B: 0, C: 0, D: 0 };
  rows.forEach((r) => { band_counts[r.overridden_band ?? r.band]++; });
  const now = c.live();
  const live = j.id === 'job-1' ? now : null;
  const reviewed = now.reviewed;
  const flagged = rows.filter((r) => isFlagged(r) && !reviewed.includes(r.cv_id)).length;
  return {
    id: j.id, title: j.title, unit: j.unit, pod_id: podIdOf(c.tenant, j.unit), confidentiality: 'standard', demo_batch_size: 6, cv_count: rows.length, band_counts,
    created_at: j.created_at, created_by: j.created_by, flagged_open: flagged, sent: live ? live.sent : j.sent ?? 0, answered: live ? live.answered : j.answered ?? 0,
    pool_ranked: rows.length > 0, source_ref: refOfJob(c.tenant, j.id), ...(j.decided !== undefined ? { decided: j.decided, placed: j.placed ?? 0 } : {}),
  };
}

/** Answers the jobs routes; returns undefined for anything else so index.ts carries on. */
export function jobsMock(method: string, pathname: string, q: URLSearchParams, b: Record<string, unknown>, c: JobsCtx): unknown {
  const t = c.tenant;
  const writer = () => { if (c.role === 'viewer') throw fail(403, 'forbidden'); };
  if (pathname === '/api/jobs' && method === 'GET') { const base = c.pool(); return all(t).map((j) => summary(j, c, base)); }
  if (pathname === '/api/jobs/sample-jd') return SAMPLE[t];
  if (pathname === '/api/job-source') return sourceList(t);
  if (pathname.startsWith('/api/job-source/')) {
    writer();
    const it = sourceItem(t, decodeURIComponent(pathname.slice('/api/job-source/'.length)));
    if (!it) throw fail(404, { detail: 'no such open item in the job source' });
    return it;
  }
  if (pathname === '/api/jobs/draft') {
    writer();
    const text = String(b.text ?? '');
    if (text.trim().length < 30) throw fail(400, { detail: 'text is missing or shorter than 30 characters' });
    if (text.length > 20000) throw fail(413, { detail: 'text is longer than 20,000 characters' });
    return { ...draftFrom(text, c.aiOn), pool_size: c.pool().length };
  }
  if (pathname === '/api/jobs' && method === 'POST') {
    writer();
    const title = String(b.title ?? '').trim();
    const crit = b.criteria as Criteria | undefined;
    const reasons = refuseReasons(title, crit);
    if (reasons.length) throw fail(422, { detail: 'criteria refused', reasons });
    const base = slug(title); let id = base;
    for (let n = 2; all(t).some((j) => j.id === id); n++) id = `${base}-${n}`;
    const renum = (xs: CriterionDraft[], p: string) => xs.filter((x) => x.text.trim()).map((x, i) => ({ id: `${p}${i + 1}`, text: x.text.trim(), keywords: x.keywords?.length ? x.keywords : keywordsOf(x.text) }));
    const criteria: Criteria = { ...(crit as Criteria), title, must_haves: renum(crit!.must_haves, 'm'), nice_to_haves: renum(crit!.nice_to_haves ?? [], 'n') };
    const unit = b.unit ? String(b.unit) : null;
    const ref = typeof b.source_ref === 'string' ? b.source_ref : null;
    if (ref && !sourceItem(t, ref)) throw fail(404, { detail: 'no such open item in the job source' });
    if (ref) { const had = claimRef(t, ref, id); if (had) throw fail(409, { detail: 'already imported', job_id: had, ref }); c.emit('job.imported', { job_id: id, ref }, 'time_to_shortlist'); }
    created[t].unshift({ id, title, unit: unit ?? '', created_at: new Date().toISOString(), created_by: c.role, pool: 'none', criteria });
    c.emit('job.created', { job_id: id }, 'time_to_shortlist');
    return { id, title, unit, source_ref: ref, __status: 201 };
  }
  const m = /^\/api\/jobs\/([^/]+)(\/score-pool|\/ranked)?$/.exec(pathname);
  if (!m) return undefined;
  const j = all(t).find((x) => x.id === decodeURIComponent(m[1]));
  if (m[2] === '/score-pool') {
    writer();
    if (!j) throw fail(404, { detail: 'job not found' });
    const base = c.pool(); const n = base.length;
    if (j.pool !== 'none' || j.runId) return { run_id: null, n: 0, already: rowsOf(j, c, base, base).length || n, est_cost_usd: 0 };
    j.runId = c.startRun(n);
    c.emit('run.started', { run_id: j.runId, job_id: j.id });
    return { run_id: j.runId, n, already: 0, est_cost_usd: c.aiOn ? Math.round(n * 0.0005 * 10000) / 10000 : 0, __status: 202 };
  }
  if (!j || j.id === 'job-1') return undefined; // job-1 detail and its ranked list stay with index.ts
  if (m[2] === '/ranked') { const r = c.ranked(q); return { ...r, rows: rowsOf(j, c, r.rows, c.pool()) }; }
  const job: Job = { id: j.id, title: j.title, unit: j.unit, confirmed: true, source_ref: refOfJob(t, j.id), criteria: { ...(j.criteria ?? { ...draftFrom(SAMPLE[t].text, true).criteria, title: j.title }) } };
  return job;
}
