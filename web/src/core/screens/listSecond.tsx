// Second AI check as a result beside the first score (owner review 15 Dec): a small chip on the row and in the evidence header.
import type { SecondPass } from '../types';
import { S } from '../strings';

/** Small second-check chip: `2nd 91%` in its band colour, a spinner while it runs, nothing when there is no result. */
export function SecondChip({ sp, size = 'sm' }: { sp?: SecondPass; size?: 'sm' | 'md' }) {
  const tid = size === 'sm' ? 'second-chip' : undefined; // the row chip carries the test id; the pane header copy does not
  if (!sp || sp.status === 'none' || sp.status === 'unavailable') return null;
  const sm = size === 'sm' ? ' score-sm' : '';
  if (sp.status === 'pending') return <span className={`score score-pending${sm}`} data-testid={tid} title={S.secTitle} aria-label={`${S.secTitle} · ${S.secRunning}`}><i className="spin" /></span>;
  if (sp.score == null || sp.band == null) return null;
  const label = `${S.secTitle} · Band ${sp.band} · ${sp.score}%`;
  return <span className={`score score-${sp.band.toLowerCase()} score-2nd${sm}`} data-testid={tid} data-band={sp.band} title={label} aria-label={label}>{S.secShort(sp.score)}</span>;
}
