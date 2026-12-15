// One-line facts for an Inspector event: ≤ 4 words, built from props, never the server's sentence.
import type { InspectorEvent } from '../../types';
import { FAULT_WORD } from '../../strings/inspector';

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
const GUARD_KIND: Record<string, string> = { injection: 'Injection blocked', pii: 'PII masked', unreadable: 'Unreadable scan held', ocr: 'Unreadable scan held' };

const FACTS: Record<string, (p: Record<string, unknown>, e: InspectorEvent) => string> = {
  'run.started': (p) => `${n(p.n ?? p.total)} CVs`,
  'run.finished': (p, e) => [p.cvs != null ? `${p.cvs} CVs` : '', money(p.cost_usd ?? e.cost_usd)].filter(Boolean).join(' · '),
  'cvs.uploaded': (p) => `${n(p.n)} CVs`,
  'intake.pulled': (p) => `${n(p.received)} new`,
  'list.filtered': () => 'Cached · $0.00',
  'guardrail.shown': (p) => GUARD_KIND[String(p.kind)] ?? `${n(p.kind)} caught`,
  'cv.integrity_flagged': (p) => `${n(p.cv_id)} flagged`,
  'cv.integrity_reviewed': (p) => `${n(p.cv_id)} ${p.decision === 'confirmed' ? 'excluded' : 'cleared'}`,
  'band.overridden': (p) => `Band → ${n(p.band)}`,
  'shortlist.added': (p) => `${n(p.n)} added`,
  'shortlist.check_failed': (p) => `${n(p.n)} flagged · blocked`,
  'shortlist.sent_unchecked': (p) => `${n(p.n)} unchecked`,
  'second_pass.started': (p) => `${n(p.n)} CVs`,
  'guest.link_sent': () => 'Link created',
  'guest.opened': () => 'Link opened',
  'guest.answered': (p) => n(p.action, 'Answered'),
  'link.delivered': (p) => `To ${n(p.audience, 'reviewer')}`,
  'link.revoked': () => 'Link revoked',
  'job.created': (p) => n(p.job_id ?? p.id, 'New job'),
  'decision.logged': (p) => `${n(p.decision, 'Decided')} · ${n(p.reviewers ?? p.n, '1')} of ${n(p.reviewers ?? p.n, '1')}`,
  'submittal.moved': (p) => `→ ${n(p.status ?? p.to)}`,
  'erp.placement_webhook': (p) => `${n(p.alias ?? p.engineer, 'Engineer')} placed`,
  'ai.off': () => 'Keyword rules on',
  'ai.on': () => 'AI scoring back',
  'ai.fallback': (p) => `${n(p.cv_id, 'CV')} → keyword rules`,
  'ai.quota': () => 'Provider limit hit',
  'fault.set': (p) => (p.fault ? FAULT_WORD[String(p.fault)] ?? String(p.fault) : 'Cleared'),
  'allowance.requested': (p) => money(p.amount_usd),
  'allowance.approved': (p) => `${money(p.amount_usd)} approved`,
  'allowance.declined': (p) => `${money(p.amount_usd)} declined`,
  'incident.updated': () => 'Ticket updated',
  'rescore.finished': (p) => `${n(p.n)} re-scored`,
};

/** The metric an event feeds, when the server did not tag it. */
const METRIC: Record<string, string> = {
  'run.finished': 'cost_per_run', 'run.started': 'cost_per_run', 'list.filtered': 'cache_hit_rate', 'guardrail.shown': 'guardrail_catch_rate',
  'cv.integrity_flagged': 'guardrail_catch_rate', 'shortlist.check_failed': 'guardrail_catch_rate', 'band.overridden': 'override_rate',
  'job.created': 'time_to_shortlist', 'guest.link_sent': 'time_to_shortlist', 'link.delivered': 'time_to_shortlist', 'guest.answered': 'time_to_shortlist',
  'decision.logged': 'time_to_shortlist', 'submittal.moved': 'time_to_placement', 'ai.off': 'fallback_share', 'ai.fallback': 'fallback_share', 'ai.quota': 'fallback_share',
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
