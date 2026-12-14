import type { Metrics } from './types';

const usd = (n: number, d: number) => `$${n.toFixed(d)}`;

/** Cost-per-run tile: a run that was pure cache replay cost nothing, and says so; the measured cold figure rides underneath. */
export function costTile(m: Pick<Metrics, 'cost_per_run_usd' | 'cost_per_cv_measured_usd' | 'cost_per_cv_cold_usd'> | null): { value: string; note: string } {
  const cold = m?.cost_per_cv_cold_usd ?? null;
  const ref = cold ?? m?.cost_per_cv_measured_usd ?? null;
  const refNote = ref == null ? '' : ` · cold ${usd(ref, 5)} per CV${cold == null ? ' (measured on live)' : ''}`;
  if (m?.cost_per_run_usd == null) return { value: 'no run yet', note: `gate $0.12${refNote}` };
  if (m.cost_per_run_usd === 0) return { value: '$0.00 (from cache)', note: `gate $0.12${refNote}` };
  return { value: usd(m.cost_per_run_usd, 4), note: `gate $0.12${refNote}` };
}

/** Time-to-shortlist tile: never faked. Empty until a shortlist link has been sent since the last reset. */
export function ttsTile(m: Pick<Metrics, 'time_to_shortlist_s'> | null): { value: string; note: string } {
  const s = m?.time_to_shortlist_s;
  if (s == null) return { value: 'not measured yet', note: 'No shortlist sent since the reset. Send one to measure it: upload, score, share the link.' };
  const t = Math.round(s);
  return { value: t < 60 ? `${t} s` : `${Math.floor(t / 60)} min ${String(t % 60).padStart(2, '0')} s`, note: 'Upload → shared shortlist · target ≤ 15 min' };
}
