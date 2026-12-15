// Second AI check as a result beside the first score (owner review 15 Dec): a small chip on the row and in the evidence header.
import type { Band, SecondPass } from '../types';
import { S } from '../strings';

/** Small second-check chip: `2nd 91%` in its band colour, a spinner while it runs, nothing when there is no result. */
export function SecondChip({ sp, size = 'sm' }: { sp?: SecondPass; size?: 'sm' | 'md' }) {
  if (!sp || sp.status === 'none' || sp.status === 'unavailable') return null;
  const sm = size === 'sm' ? ' score-sm' : '';
  if (sp.status === 'pending') return <span className={`score score-pending${sm}`} data-testid="second-chip" title={S.secTitle} aria-label={`${S.secTitle} · ${S.secRunning}`}><i className="spin" /></span>;
  const band: Band = sp.band ?? 'D';
  const label = `${S.secTitle} · Band ${band} · ${sp.score ?? 0}%`;
  return <span className={`score score-${band.toLowerCase()} score-2nd${sm}`} data-testid="second-chip" data-band={band} title={label} aria-label={label}>{S.secShort(sp.score ?? 0)}</span>;
}
