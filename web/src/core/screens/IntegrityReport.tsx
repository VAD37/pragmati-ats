import { useState } from 'react';
import type { Integrity, IntegrityReview } from '../types';
import { Button, Icon, WhyBox } from '../components/ui';
import { S, roleLabel } from '../strings';
import { fmtTime, refToLineId, spanLabel } from '../util';
import '../styles/list.css';

/** Finding block of the evidence pane (contract C6.4): title, `Found:`, one bullet per finding, then `Exclude` / `Clear`.
 *  After a decision the two buttons become one line. A CV with no finding renders nothing.
 *  `source="second"` marks findings that came from the second AI check. */
export function IntegrityReport({ integrity, review, busy, onJump, onReview, heading, testId = 'integrity-report', source }: {
  integrity: Integrity; review: IntegrityReview | null | undefined; busy: boolean; heading?: string; testId?: string; source?: 'second';
  onJump: (lineId: string) => void; onReview: (decision: 'confirmed' | 'cleared', note: string) => void;
}) {
  const [why, setWhy] = useState<string | null>(null); // null = the reason box is closed
  if (integrity.status !== 'flagged') return null;
  const title = heading ?? S.findTitle;
  const t = review ? fmtTime(review.at) : null;
  return (
    <section className="fb" aria-label={title} data-testid={testId}>
      <header className="facts-head"><Icon name="flag" /><h3>{title}</h3></header>
      <div className="facts-label">{S.found}:</div>
      <ul className="facts-list">
        {integrity.findings.map((f, i) => (
          <li key={i} data-testid="integrity-finding">
            <span className="fb-item">
              <span data-quote>{f.label}</span>
              {f.line_refs.map((ref) => <button key={ref} type="button" className="fb-ref mono num" onClick={() => onJump(refToLineId(ref))}>{spanLabel(refToLineId(ref))}</button>)}
              {source === 'second' && <span className="muted">· {S.viaSecond}</span>}
            </span>
          </li>
        ))}
      </ul>
      {review && t ? (
        <div className="fb-done num" role="status" data-testid="integrity-reviewed" title={t.title}>
          {(review.decision === 'confirmed' ? S.excluded : S.cleared)(roleLabel(review.by), t.text)}
        </div>
      ) : why !== null ? (
        <>
          <WhyBox value={why} onChange={setWhy} label={S.whyLabel} rows={2} />
          <div className="fb-actions">
            <Button size="sm" disabled={busy || why.trim().length < 20} onClick={() => onReview('confirmed', why.trim())}>{S.save}</Button>
            <Button size="sm" onClick={() => setWhy(null)}>{S.cancel}</Button>
          </div>
        </>
      ) : (
        <div className="fb-actions">
          <Button size="sm" icon="x" disabled={busy} onClick={() => setWhy('')}>{S.exclude}</Button>
          <Button size="sm" icon="check" disabled={busy} onClick={() => onReview('cleared', '')}>{S.clearFinding}</Button>
        </div>
      )}
    </section>
  );
}
