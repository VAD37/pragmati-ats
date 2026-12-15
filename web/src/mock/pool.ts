// Mock of GET /api/pool (the shared talent pool). Owned by the pool group. Deterministic: same people, same ranks, every load.
// Silico: 48 engineers over 6 client pods, ranked for the seeded demands in mock/jobs.ts. Carbon: its own 24 people, no pods.
import type { Band } from '../core/types';
import type { LockStatus, PoolItem, PoolPage, PoolPod, PoolSeen, PoolStage, PoolStatus } from '../core/types.pool';
import { seededJobs } from './jobs';

type Tenant = 'default' | 'silico';
const bandOf = (s: number): Band => (s >= 80 ? 'A' : s >= 55 ? 'B' : s >= 30 ? 'C' : 'D');
const at = (d: string, h = 9) => `${d}T${String(h).padStart(2, '0')}:00:00+00:00`;
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

/* ---------- Silico ---------- */
type Fam = 'go' | 'java' | 'sre' | 'data' | 'fe' | 'qa' | 'mobile' | 'py' | 'game' | 'full' | 'devops' | 'ds';
const ROLES: [Fam, string, string[]][] = [
  ['go', 'Backend Engineer (Go)', ['Go', 'Kubernetes', 'gRPC', 'PostgreSQL', 'Kafka']],
  ['java', 'Backend Engineer (Java)', ['Java', 'Spring', 'Kafka', 'PostgreSQL', 'AWS']],
  ['sre', 'Platform SRE', ['Kubernetes', 'Terraform', 'AWS', 'Prometheus', 'Go']],
  ['data', 'Data Engineer', ['Python', 'Spark', 'Kafka', 'Airflow', 'SQL']],
  ['fe', 'Frontend Engineer', ['React', 'TypeScript', 'Next.js', 'GraphQL']],
  ['qa', 'QA Automation Engineer', ['Playwright', 'TypeScript', 'Cypress', 'API testing']],
  ['mobile', 'Mobile Engineer', ['React Native', 'Kotlin', 'Swift', 'TypeScript']],
  ['py', 'Python Backend Engineer', ['Python', 'FastAPI', 'FHIR', 'PostgreSQL', 'AWS']],
  ['game', 'Game Backend Engineer', ['Go', 'Redis', 'Unity', 'gRPC']],
  ['full', 'Full-stack Engineer', ['Node.js', 'React', 'TypeScript', 'PostgreSQL', 'AWS']],
  ['devops', 'DevOps Engineer', ['Terraform', 'Azure', 'Kubernetes', 'Helm', 'GitHub Actions']],
  ['ds', 'Data Scientist', ['Python', 'PyTorch', 'SQL', 'MLflow']],
];
/** Which role families each seeded Silico demand ranks. si-qa is not ranked yet (Home's `Rank the CV pool` rule), so nobody is seen there. */
const DEMAND_FAMS: Record<string, Fam[]> = {
  'job-1': ['go', 'sre', 'devops', 'game'], 'si-java': ['java', 'full'], 'si-go': ['go', 'sre', 'devops'], 'si-sre-us': ['sre', 'devops', 'go'],
  'si-fhir': ['py', 'data', 'full'], 'si-rn': ['mobile', 'fe'], 'si-kafka': ['data', 'py', 'ds'], 'si-game': ['game', 'go'],
  'si-claims': ['java', 'full'], 'si-ins-fe': ['fe', 'full', 'qa'],
};
/** The seven engineers the job-1 ranked list shows keep the same story here (index.ts SEEDS cv-11..cv-17). */
const FIXED_ROLE: Record<number, number> = { 1: 0, 2: 0, 3: 2, 4: 2, 5: 10, 6: 0, 7: 2 };
const LOCKS: Record<number, { status: LockStatus; job: string; since: string }> = {
  2: { status: 'SOFT_LOCKED', job: 'si-go', since: at('2026-12-13', 10) },
  19: { status: 'SOFT_LOCKED', job: 'si-kafka', since: at('2026-12-14', 7) },
  27: { status: 'SOFT_LOCKED', job: 'si-fhir', since: at('2026-12-12', 8) },
  29: { status: 'SOFT_LOCKED', job: 'si-claims', since: at('2026-12-15', 3) },
  11: { status: 'HARD_LOCKED', job: 'si-kafka', since: at('2026-12-10', 9) },
  28: { status: 'HARD_LOCKED', job: 'si-game', since: at('2026-12-11', 4) },
  4: { status: 'PLACED', job: 'si-go', since: at('2026-12-15', 2) },
  33: { status: 'PLACED', job: 'si-ins-fe', since: at('2026-12-01', 2) },
};
const BENCH: Record<number, string> = { 1: '2026-12-28', 7: '2026-12-28', 14: '2027-01-12', 22: '2027-01-05', 40: '2027-01-19', 46: '2027-02-02' };
const AGENCY: Record<number, string> = { 4: '2027-06-13', 16: '2027-03-31', 38: '2027-05-20' };
const SEEN_N = [0, 1, 2, 3, 1, 2, 1, 4];

const STEPS = ['SUBMITTED', 'INTERVIEW_FINAL', 'OFFER_ACCEPTED', 'PLACED'];
const LOCK_STEP: Record<string, string> = { SOFT_LOCKED: 'INTERVIEW_FINAL', HARD_LOCKED: 'OFFER_ACCEPTED', PLACED: 'PLACED' };
/** Contract Q3: the demand that holds the person, with each step reached, one day apart, ending at the lock's time. */
function stageOf(lock: { status: LockStatus; job: string; since: string }, job: { id: string; title: string; unit: string }): PoolStage {
  const upto = STEPS.indexOf(LOCK_STEP[lock.status] ?? 'SUBMITTED');
  const end = new Date(lock.since).getTime();
  const steps = STEPS.slice(0, upto + 1).map((status, k) => ({ status, at: new Date(end - (upto - k) * 86_400_000).toISOString() }));
  return { job_id: job.id, job_title: job.title, pod: job.unit, status: steps[steps.length - 1].status, steps };
}

function silico(): { items: PoolItem[]; pods: PoolPod[] } {
  const jobs = seededJobs('silico');
  const byId = Object.fromEntries(jobs.map((j) => [j.id, j]));
  const items: PoolItem[] = [];
  for (let n = 1; n <= 48; n++) {
    const [fam, role, skills] = ROLES[FIXED_ROLE[n] ?? (n * 5) % ROLES.length];
    const fits = jobs.filter((j) => j.ranked && (DEMAND_FAMS[j.id] ?? []).includes(fam));
    const lock = LOCKS[n];
    // every engineer in the job-1 list is ranked there; the rest rotate through the demands that fit their family
    let ids = fits.map((j) => j.id);
    ids = [...ids.slice(n % Math.max(1, ids.length)), ...ids.slice(0, n % Math.max(1, ids.length))].slice(0, n <= 7 ? Math.max(1, SEEN_N[n % 8]) : SEEN_N[n % 8]);
    if (n <= 7 && !ids.includes('job-1')) ids = ['job-1', ...ids].slice(0, 3);
    if (lock && !ids.includes(lock.job)) ids = [lock.job, ...ids];
    const seen_in: PoolSeen[] = ids.map((id, k) => {
      const score = Math.max(28, 94 - ((n * 11 + k * 17) % 52));
      return { job_id: id, job_title: byId[id].title, pod: byId[id].unit, score, band: bandOf(score) };
    }).sort((a, b) => b.score - a.score);
    items.push({
      candidate_id: `cand-${n}`, cv_id: `cv-${10 + n}`, ref: `Engineer #${String(n).padStart(2, '0')}`, role, years: 3 + ((n * 7) % 11), skills,
      source: BENCH[n] ? 'Internal bench' : AGENCY[n] ? 'TalentBridge' : n % 3 === 0 ? 'Referral' : 'Direct',
      agency_owned_until: AGENCY[n] ?? null, bench_rolloff_date: BENCH[n] ?? null,
      lock: lock ? { status: lock.status, pod: byId[lock.job].unit, since: lock.since, blocks: true } : { status: 'AVAILABLE', pod: null, since: null, blocks: false },
      seen_in, stages: lock ? [stageOf(lock, byId[lock.job])] : [],
    });
  }
  const podNames = [...new Set(jobs.map((j) => j.unit))];
  const pods = podNames.map((name) => ({
    id: slug(name), name, demands: jobs.filter((j) => j.unit === name).length,
    engineers: items.filter((i) => i.seen_in.some((s) => s.pod === name) || i.lock.pod === name).length,
  }));
  return { items, pods };
}

/* ---------- Carbon: names, branches, no pods ---------- */
const CARBON: [string, string, number, string[]][] = [
  ['Nguyen Thi Lan', 'Credit Director', 14, ['Credit analysis', 'Basel III', 'SBV Circular 09', 'Loan portfolio']],
  ['Tran Minh Quan', 'Credit Manager', 11, ['Credit analysis', 'Basel II', 'Corporate lending']],
  ['Le Hoang Nam', 'Senior Credit Analyst', 8, ['Credit analysis', 'Financial statements', 'SME lending']],
  ['Pham Thu Ha', 'Credit Analyst', 5, ['Financial statements', 'Collateral', 'Excel']],
  ['Do Quoc Bao', 'Relationship Manager', 6, ['SME lending', 'CRM', 'Trade finance']],
  ['Vo Thanh Tam', 'Branch Teller', 4, ['Cash handling', 'Core banking', 'KYC']],
  ['Bui Anh Tuan', 'Branch Teller', 3, ['Cash handling', 'KYC']],
  ['Dang Kim Ngan', 'Risk Officer', 7, ['Operational risk', 'Basel III', 'Audit']],
  ['Hoang Van Duc', 'Chief Risk Officer', 18, ['Risk governance', 'Basel III', 'ALCO']],
  ['Ngo Thi Mai', 'Credit Analyst', 4, ['Financial statements', 'Excel', 'SME lending']],
  ['Phan Duc Long', 'Corporate Credit Manager', 12, ['Corporate lending', 'Syndication', 'Credit analysis']],
  ['Truong My Linh', 'Branch Teller', 2, ['Cash handling', 'Customer service']],
  ['Ly Quang Huy', 'Relationship Manager', 9, ['Corporate lending', 'CRM', 'Cash management']],
  ['Huynh Bao Chau', 'Compliance Officer', 6, ['AML', 'KYC', 'SBV Circular 09']],
  ['Dinh Cong Thanh', 'Senior Credit Analyst', 10, ['Credit analysis', 'Basel II', 'Real estate']],
  ['Mai Phuong Thao', 'Branch Teller', 5, ['Cash handling', 'Core banking', 'FX']],
  ['Cao Minh Khoa', 'Risk Officer', 8, ['Market risk', 'VaR', 'Python']],
  ['Lam Thu Trang', 'SME Credit Analyst', 3, ['SME lending', 'Financial statements']],
  ['Vu Hai Dang', 'Credit Manager', 13, ['Credit analysis', 'Workout', 'Basel III']],
  ['Kieu Ngoc Anh', 'Relationship Manager', 7, ['SME lending', 'Trade finance', 'CRM']],
  ['Ta Van Hieu', 'Branch Teller', 3, ['Cash handling', 'KYC', 'Core banking']],
  ['Quach Thi Yen', 'Credit Analyst', 6, ['Financial statements', 'Collateral', 'SBV Circular 39']],
  ['Doan Minh Tri', 'Risk Officer', 11, ['Credit risk', 'IFRS 9', 'Basel III']],
  ['La Thanh Huong', 'Compliance Officer', 9, ['AML', 'Sanctions', 'Audit']],
];
const C_FAMS: Record<string, RegExp> = { 'job-1': /credit (director|manager)|chief risk/i, 'cb-ccm': /credit|relationship/i, 'cb-teller': /teller/i, 'cb-cro': /risk/i };
const C_LOCKS: Record<number, { status: LockStatus; since: string }> = {
  3: { status: 'SOFT_LOCKED', since: at('2026-12-14', 3) }, 15: { status: 'SOFT_LOCKED', since: at('2026-12-13', 9) },
  11: { status: 'HARD_LOCKED', since: at('2026-12-09', 4) }, 9: { status: 'PLACED', since: at('2026-12-02', 2) },
};

function carbon(): { items: PoolItem[]; pods: PoolPod[] } {
  const jobs = seededJobs('default').filter((j) => j.ranked);
  const items = CARBON.map(([name, role, years, skills], i): PoolItem => {
    const n = i + 1;
    const fit = jobs.filter((j) => (n <= 7 && j.id === 'job-1') || C_FAMS[j.id]?.test(role)).slice(0, 3); // the job-1 list holds cv-01..cv-07
    const seen_in = fit.map((j, k) => { const score = Math.max(30, 95 - ((n * 13 + k * 19) % 55)); return { job_id: j.id, job_title: j.title, pod: null, score, band: bandOf(score) }; }).sort((a, b) => b.score - a.score);
    const lock = C_LOCKS[n];
    return {
      candidate_id: `ccand-${n}`, cv_id: n <= 7 ? `cv-0${n}` : `ccv-${n}`, ref: name, role, years, skills,
      source: n === 4 || n === 18 ? 'TalentBridge' : n % 4 === 0 ? 'VietJobs board' : n % 5 === 0 ? 'Internal' : 'Direct',
      agency_owned_until: n === 4 ? '2027-06-13' : n === 18 ? '2027-02-28' : null, bench_rolloff_date: null,
      lock: lock ? { status: lock.status, pod: null, since: lock.since } : { status: 'AVAILABLE', pod: null, since: null }, seen_in,
    };
  });
  return { items, pods: [] };
}

const isStatus = (i: PoolItem, s: PoolStatus): boolean => (s === 'bench' ? !!i.bench_rolloff_date : i.lock.status === s.toUpperCase());
const STATUSES: PoolStatus[] = ['available', 'soft_locked', 'hard_locked', 'placed', 'bench'];

/** GET /api/pool. `counts` cover the pod and search scope (not the status filter); `total` is what matches every filter; `pods` are the whole pool. */
export function poolMock(t: Tenant, q: URLSearchParams): PoolPage {
  const { items, pods } = t === 'silico' ? silico() : carbon();
  const text = (q.get('q') ?? '').trim().toLowerCase();
  const pod = q.get('pod');
  const podName = pods.find((p) => p.id === pod || p.name === pod)?.name;
  const scoped = items.filter((i) => (!text || [i.ref, i.role, ...i.skills].some((s) => s.toLowerCase().includes(text)))
    && (!pod || i.seen_in.some((s) => s.pod === podName) || i.lock.pod === podName));
  const counts = Object.fromEntries(STATUSES.map((s) => [s, scoped.filter((i) => isStatus(i, s)).length])) as Record<PoolStatus, number>;
  const status = q.get('status') as PoolStatus | null;
  const hits = status && STATUSES.includes(status) ? scoped.filter((i) => isStatus(i, status)) : scoped;
  const offset = Number(q.get('offset') ?? 0) || 0;
  const limit = Number(q.get('limit') ?? 200) || 200;
  return { total: hits.length, counts, pods, items: hits.slice(offset, offset + limit) };
}
