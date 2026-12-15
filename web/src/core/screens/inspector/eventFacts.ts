// One-line facts for an Inspector event: ≤ 4 words, built from props, never the server's sentence.
import type { InspectorEvent } from '../../types';
import { FACT as T, FAULT_WORD } from '../../strings/inspector';

export type EventFilter = 'All' | 'Guards' | 'Cost' | 'Guest';

const n = (v: unknown, d = '?') => (v == null || v === '' ? d : String(v));
export function money(v: unknown): string {
  const x = Number(v);
  if (!Number.isFinite(x)) return '';
  if (x === 0) return '$0.00';
  if (x < 0.01) return `$${x.toFixed(4)}`;
  if (x < 1) return `$${x.toFixed(3)}`;
  return `$${x.toFixed(2)}`;
}
const GUARD_KIND = (k: string): string | undefined => ({ injection: T.injection, pii: T.pii, unreadable: T.unreadable, ocr: T.unreadable } as Record<string, string>)[k];

const FACTS: Record<string, (p: Record<string, unknown>, e: InspectorEvent) => string> = {
  'run.started': (p) => T.cvs(n(p.n ?? p.total)),
  'run.finished': (p, e) => [p.cvs != null ? T.cvs(String(p.cvs)) : '', money(p.cost_usd ?? e.cost_usd)].filter(Boolean).join(' · '),
  'cvs.uploaded': (p) => T.cvs(n(p.n)),
  'intake.pulled': (p) => T.newN(n(p.received)),
  'list.filtered': () => T.cachedFree,
  'guardrail.shown': (p) => GUARD_KIND(String(p.kind)) ?? T.caught(n(p.kind)),
  'cv.integrity_flagged': (p) => T.flagged(n(p.cv_id)),
  'cv.integrity_reviewed': (p) => `${n(p.cv_id)} ${p.decision === 'confirmed' ? T.excluded : T.cleared}`,
  'band.overridden': (p) => T.band(n(p.band)),
  'shortlist.added': (p) => T.added(n(p.n)),
  'shortlist.check_failed': (p) => T.flaggedBlocked(n(p.n)),
  'shortlist.sent_unchecked': (p) => T.unchecked(n(p.n)),
  'second_pass.started': (p) => T.cvs(n(p.n)),
  'guest.link_sent': () => T.linkCreated,
  'guest.opened': () => T.linkOpened,
  'guest.answered': (p) => n(p.action, T.answered),
  'link.delivered': (p) => T.to(n(p.audience, T.reviewer)),
  'link.revoked': () => T.linkRevoked,
  'job.created': (p) => n(p.job_id ?? p.id, T.newJob),
  'decision.logged': (p) => `${n(p.decision, T.decided)} · ${n(p.reviewers ?? p.n, '1')} ${T.ofN} ${n(p.reviewers ?? p.n, '1')}`,
  'submittal.moved': (p) => `→ ${n(p.status ?? p.to)}`,
  'erp.placement_webhook': (p) => `${n(p.alias ?? p.engineer, T.engineer)} ${T.placed}`,
  'ai.off': () => T.kwOn,
  'ai.on': () => T.aiBack,
  'ai.fallback': (p) => `${n(p.cv_id, T.cv)} → ${T.toKw}`,
  'ai.quota': () => T.limit,
  'fault.set': (p) => (p.fault ? FAULT_WORD[String(p.fault)] ?? String(p.fault) : T.faultCleared),
  'allowance.requested': (p) => money(p.amount_usd),
  'allowance.approved': (p) => `${money(p.amount_usd)} ${T.approved}`,
  'allowance.declined': (p) => `${money(p.amount_usd)} ${T.declined}`,
  'incident.updated': () => T.ticket,
  'rescore.finished': (p) => T.rescored(n(p.n)),
};

/** The metric an event feeds, when the server did not tag it. */
const METRIC: Record<string, string> = {
  'run.finished': 'cost_per_run', 'run.started': 'cost_per_run', 'list.filtered': 'cache_hit_rate', 'guardrail.shown': 'guardrail_catch_rate',
  'cv.integrity_flagged': 'guardrail_catch_rate', 'shortlist.check_failed': 'guardrail_catch_rate', 'band.overridden': 'override_rate',
  'job.created': 'time_to_shortlist', 'guest.link_sent': 'time_to_shortlist', 'link.delivered': 'time_to_shortlist', 'guest.answered': 'time_to_shortlist',
  'decision.logged': 'time_to_decision', 'submittal.moved': 'time_to_placement', 'ai.off': 'fallback_share', 'ai.fallback': 'fallback_share', 'ai.quota': 'fallback_share',
  'erp.placement_webhook': 'time_to_placement',
};

export function eventFacts(e: InspectorEvent): string {
  const f = FACTS[e.name];
  const p = e.props ?? {};
  const text = f ? f(p, e) : '';
  return text.split(/\s+/).filter(Boolean).slice(0, 5).join(' ');
}
export const eventMetric = (e: InspectorEvent): string | null => e.metric ?? METRIC[e.name] ?? null;

export function matches(e: InspectorEvent, f: EventFilter): boolean {
  if (f === 'All') return true;
  if (f === 'Guards') return e.level === 'guard' || e.name.startsWith('guardrail.') || e.name.startsWith('cv.integrity') || e.name === 'shortlist.check_failed';
  if (f === 'Cost') return e.level === 'cost' || (e.cost_usd != null && e.cost_usd > 0) || e.name.startsWith('run.') || e.name.startsWith('ai.') || e.name.startsWith('allowance.') || e.name === 'list.filtered';
  return e.name.startsWith('guest.') || e.name.startsWith('link.') || e.name === 'decision.logged' || e.name === 'submittal.moved';
}

/** Tone of the line marker: guards blue, fallbacks amber, cost brand, the rest muted. */
export function tone(e: InspectorEvent): 'guard' | 'warn' | 'cost' | 'info' {
  if (matches(e, 'Guards')) return 'guard';
  if (e.level === 'warn' || e.name === 'ai.off' || e.name === 'ai.fallback' || e.name === 'ai.quota' || e.name === 'fault.set') return 'warn';
  if (e.level === 'cost' || e.name === 'run.finished') return 'cost';
  return 'info';
}
