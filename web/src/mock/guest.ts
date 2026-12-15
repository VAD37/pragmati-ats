// Mock guest payload (group G). index.ts routes /api/guest/* here. Fixed tokens, mock only: /g/demo, /g/demo15 (15 must-haves),
// /g/demo-mixed (a Band C person, a must-have whose line was dropped, one held back), /g/demo-kw (keyword rows),
// /g/demo-signals (Codility and English pills, which the real API does not send), /g/demo-empty, /g/expired, /g/revoked.
// Shapes follow docs/ux/v2-api.md "Guest page: full view fields".
import type { Guest, GuestAnswer, GuestProfile, Line, Row, ScorePart, TenantConfig } from '../core/types';
import type { GuestMustHave } from '../core/types.guest';

type Tenant = 'default' | 'silico';
const fail = (status: number, detail: unknown) => Object.assign(new Error(JSON.stringify({ detail })), { status });

const DEMO: Record<Tenant, string[]> = { default: ['cv-01', 'cv-02', 'cv-03'], silico: ['cv-11', 'cv-12', 'cv-14'] };
const LOW: Record<Tenant, string> = { default: 'cv-06', silico: 'cv-16' };
const AUDIENCE: Record<Tenant, string> = { default: 'Risk Committee', silico: 'Client lead' };
const ROLES: Record<Tenant, string[]> = {
  default: ['Senior Credit Manager', 'Corporate Credit Lead', 'Credit Analyst', 'Branch Credit Officer', 'Credit Officer'],
  silico: ['Staff Go/K8s Engineer', 'Senior Go Engineer', 'Platform Engineer', 'Backend Engineer', 'Backend Engineer'],
};
const MUST: Record<Tenant, string[]> = {
  default: ['Credit analysis', 'Basel II / III', 'Loan portfolio >$10M', 'SBV Circular 09', 'Vietnamese + English',
    'IFRS 9 provisioning', 'Corporate lending, 5+ years', 'Team lead of 5+', 'Credit committee papers', 'Collateral valuation',
    'Stress testing', 'AML / KYC controls', 'Internal rating models', 'Audit findings closed', 'CFA or equivalent'],
  silico: ['Go in production', 'Kubernetes', 'Distributed systems', 'English C1', 'Codility pass',
    'gRPC APIs', 'PostgreSQL at scale', 'Terraform', 'On-call ownership', 'CI/CD pipelines',
    'Observability (Prometheus)', 'Kafka or NATS', 'Design docs', 'Mentoring', 'US time-zone overlap'],
};
const VERDICT15 = ['met', 'met', 'met', 'partial', 'met', 'missing', 'met', 'met', 'missing', 'met', 'partial', 'missing', 'met', 'missing', 'met'];
/** Server-redacted lines with the API's placeholders. Carbon keeps employers; Silico is the blind profile (employers as aliases). */
const LINES: Record<Tenant, string[]> = {
  default: [
    '[NAME] · Senior Credit Manager, Corporate Banking',
    'Led credit analysis for 120 corporate clients, 2017 to 2026.',
    'Owned Basel II / III capital reporting to the risk office.',
    'Managed a loan portfolio of $48M with arrears under 1.2%.',
    'Applied SBV Circular 09 controls across branch lending.',
    'Languages: Vietnamese (native), English (C1).',
    'Mentored 6 analysts; ran quarterly risk reviews.',
    'Wrote 40+ credit committee papers a year.',
    'Certification: CFA Level II.',
    'Education: B.Sc. Banking and Finance.',
    'Contact: [EMAIL] · [PHONE]',
    'National ID: [ID] · Expected salary: [SALARY]',
  ],
  silico: [
    '[NAME]',
    'Built Go services serving 40k requests per second in production.',
    'Ran Kubernetes clusters of 300 nodes across 3 regions.',
    'Designed distributed queues with idempotent retries.',
    'English: C1, weekly demos to US stakeholders.',
    'Codility: 92/100, passed.',
    'Mentored 6 engineers; wrote the on-call runbook.',
    'Wrote design docs for every service boundary.',
    'Fintech A, staff backend engineer, 2019 to 2026.',
    'E-commerce B, backend engineer, 2016 to 2019.',
    'Open source: [URL]',
    'Contact: [EMAIL] | [PHONE] | [ADDRESS]',
  ],
};
const cvLines = (t: Tenant): Line[] => LINES[t].map((text, i) => ({ id: `p${i < 6 ? 1 : 2}.L${i + 1}`, text }));

interface Plan { ids: string[]; fifteen: boolean; held: boolean; kw: boolean; signals: boolean }
/** A fixed demo token, or null for a token the link store must resolve. Throws 410 for the dead ones. */
export function demoPlan(token: string, t: Tenant): Plan | null {
  if (token === 'expired' || token === 'revoked') {
    throw fail(410, { message: 'link expired or revoked', status: token, at: new Date(Date.now() - 3 * 3_600_000).toISOString(), sender_unit: t === 'silico' ? 'US FinTech Pod' : 'Hanoi Central Branch', sender_role: 'recruiter', job_title: t === 'silico' ? 'Senior Go/K8s Engineers' : 'Credit Director' });
  }
  if (!token.startsWith('demo')) return null;
  if (token === 'demo-empty') return { ids: [], fifteen: false, held: false, kw: false, signals: false };
  const mixed = token === 'demo-mixed';
  return { ids: mixed ? [...DEMO[t], LOW[t]] : DEMO[t], fifteen: token === 'demo15', held: mixed, kw: token === 'demo-kw', signals: token === 'demo-signals' };
}

const answers: Record<string, Record<string, GuestAnswer>> = {};
export function resetGuestAnswers(): void { for (const k of Object.keys(answers)) delete answers[k]; }

/** `dropped`: index of a must-have whose supporting line failed the PII scan and was dropped (quote and line_id null, verdict kept). */
function mustOf(t: Tenant, verdicts: string[], lines: Line[], dropped = -1): GuestMustHave[] {
  return verdicts.map((raw, i) => {
    const v = raw === 'not_found' ? 'missing' : raw;
    const ln = v === 'missing' || i === dropped ? null : lines[(i % 8) + 1];
    return { id: `m${i}`, text: MUST[t][i] ?? `Criterion ${i + 1}`, verdict: v, quote: ln?.text ?? null, line_id: ln?.id ?? null };
  });
}

function profileOf(t: Tenant, r: Row, i: number, prefix: string, opts: { fifteen: boolean; kw: boolean; signals: boolean; dropped: boolean; answer?: GuestAnswer }): GuestProfile {
  const lines = cvLines(t);
  const must = mustOf(t, opts.fifteen ? VERDICT15 : (r.must_haves as string[]), lines, opts.dropped ? 4 : -1);
  const n = (re: RegExp, d: number) => Number(re.exec(r.reason)?.[1] ?? d);
  const years = n(/(\d+) years/, 0); const skills = n(/(\d+)\/9 skills/, 0); const nice = n(/(\d+)\/3 nice/, 0);
  const spans = (k: number) => lines.slice(1, 1 + k).map((l) => ({ line_id: l.id, quote: l.text }));
  const parts: ScorePart[] = [
    { part: 'must_haves', points: 0, max: 50, detail: '', evidence: must.filter((m) => m.line_id).map((m) => ({ line_id: m.line_id as string, quote: m.quote as string })) },
    { part: 'years', points: 0, max: 20, detail: '', evidence: spans(1) },
    { part: 'skills', points: 0, max: 20, detail: '', evidence: spans(Math.min(3, skills)) },
    { part: 'nice', points: 0, max: 10, detail: '', evidence: nice ? [{ line_id: lines[8].id, quote: lines[8].text }] : [] },
  ];
  const failed = r.flags.includes('assessment_failed');
  return {
    ref: `${prefix} #${String(i + 1).padStart(2, '0')}`, role: ROLES[t][i] ?? null, score: opts.kw ? null : r.score, band: r.band, reason: r.reason, keyword_only: opts.kw,
    flags: r.flags.filter((f) => f === 'assessment_failed' || f === 'needs_ocr'), evidence: t === 'silico' ? { parts } : parts,
    removed: { name: 1, phone: 1, email: 1, urls: 2, employers: t === 'silico' ? 2 : 0 }, residual_pii_scan: 'PASS',
    must_haves: must, facts: { years: { have: years, asked: 7 }, skills: { met: skills, total: 9 }, nice: { met: nice, total: 3 } },
    cv_lines: opts.dropped ? lines.filter((l) => l.id !== 'p1.L6') : lines, ingest: 'complete', ingest_pages: 4, ingest_pages_total: 4, ingest_chars: 11420, masked_count: t === 'silico' ? 14 : 5,
    // availability: bench or available; absent for a locked person and on tenants without pods. Codility and English only on /g/demo-signals.
    ...(t === 'silico' && !r.lock ? { availability: r.flags.includes('bench') || r.source_type === 'bench' ? 'bench' : 'available' } : {}),
    ...(opts.signals ? { codility: failed ? { score: 41, passed: false } : { score: 92 - i * 7, passed: true }, english: i === 2 ? 'B2 Client-Ready' : 'C1 Client-Ready' } : {}),
    answer: opts.answer ?? null,
  };
}

const held = (ref: string): GuestProfile => ({
  ref, held: true, held_text: 'Held back for a privacy check', held_reason: 'privacy_scan', score: null, band: null, reason: '', evidence: [], removed: {}, residual_pii_scan: 'FAIL',
});

export function buildGuest(a: {
  t: Tenant; token: string; cfg: TenantConfig; rows: Row[]; plan: Plan | null; blind: boolean; expiresAt: string;
  audience?: string | null; title: string; unit: string; kwIds: string[];
  /** {cv_id: newest reset of this link's reviewer} (ask again, offer changed): an older answer is pending again (flow.decisions). */
  resets?: Record<string, { kind: 'ask_again' | 'offer_changed'; note: string | null; at: string }>;
}): Guest {
  const { t, cfg } = a;
  const prefix = (cfg.guest as { ref_prefix?: string }).ref_prefix ?? (t === 'silico' ? 'Engineer' : 'Candidate');
  const reviewers = (cfg.guest as { reviewers?: { audience: string }[] }).reviewers;
  const ids = a.plan ? a.plan.ids : a.rows.map((r) => r.cv_id);
  const rows = ids.map((id) => a.rows.find((r) => r.cv_id === id)).filter((r): r is Row => !!r);
  const saved = answers[a.token] ?? {};
  const profiles = rows.map((r, i) => {
    const kw = a.plan ? a.plan.kw && i === 1 : a.kwIds.includes(r.cv_id);
    const ref = `${prefix} #${String(i + 1).padStart(2, '0')}`;
    const rs = a.resets?.[r.cv_id]; const ans = saved[ref];
    const reopened = !!(ans && rs && (ans.at ?? '') <= rs.at);
    const p = profileOf(t, r, i, prefix, { fifteen: !!a.plan?.fifteen && i === 0, kw, signals: !!a.plan?.signals, dropped: !!a.plan?.held && i === 3, answer: reopened ? undefined : ans });
    return reopened && rs ? { ...p, reopened: { kind: rs.kind, ...(rs.kind === 'ask_again' && rs.note ? { note: rs.note } : {}) } } : p;
  });
  if (a.plan?.held) profiles.push(held(`${prefix} #${String(profiles.length + 1).padStart(2, '0')}`));
  const k = profiles.filter((p) => p.keyword_only).length;
  return {
    job_title: a.title, unit: a.unit, expires_at: a.expiresAt, blind: a.blind, actions: cfg.ui.guestActions, profiles,
    audience: a.audience ?? reviewers?.[0]?.audience ?? AUDIENCE[t],
    compliance: { masked_fields: ['Legal Name', 'National ID', 'Phone / Email', 'Compensation'], pii_tokens_masked_count: 14 },
    disclosure: k ? { keyword_only_count: k, text_key: 'keyword_screened' } : null,
  };
}

/** POST /api/guest/{token}/answer: 400 on a short reason, 409 on a second answer without `revise` (an answer reopened since `reopenedAt` is owed again). */
export function answerGuest(token: string, b: Record<string, unknown>, cfg: TenantConfig, reopenedAt?: (ref: string) => string | undefined): { ok: boolean; revised: boolean } {
  const ref = String(b.ref ?? ''); const action = String(b.action ?? ''); const reason = String(b.reason ?? '').trim();
  if (!ref || !cfg.ui.guestActions.includes(action)) throw fail(400, 'Unknown answer');
  if (reason.length < (cfg.guest.reason_min[action] ?? 0)) throw fail(400, `Reason needs ${cfg.guest.reason_min[action]} characters`);
  const mine = (answers[token] ??= {});
  const at = reopenedAt?.(ref);
  const revised = !!mine[ref] && !(at && (mine[ref].at ?? '') <= at);
  if (revised && !b.revise) throw fail(409, 'Already answered');
  mine[ref] = { action, reason: reason || null, at: new Date().toISOString() };
  return { ok: true, revised };
}
