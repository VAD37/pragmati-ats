import { useState } from 'react';
import type { Integrity, IntegrityReview } from '../types';
import { INTEG } from '../strings';
import { refToLineId, spanLabel } from '../util';

/** Integrity report at the top of the evidence pane. Flagged CVs get the findings and two decisions; clear CVs get one quiet line. */
export function IntegrityReport({ integrity, review, busy, onJump, onReview, heading = INTEG.reportTitle, testId = 'integrity-report' }: {
  integrity: Integrity; review: IntegrityReview | null | undefined; busy: boolean; heading?: string; testId?: string;
  onJump: (lineId: string) => void; onReview: (decision: 'confirmed' | 'cleared', note: string) => void;
}) {
  const [note, setNote] = useState('');
  if (integrity.status !== 'flagged') return <div className="muted" role="note" data-testid={`${testId}-clear`}>{INTEG.none}</div>;
  const n = integrity.findings.length;
  return (
    <section className="card-ai" aria-label={heading} data-testid={testId} style={{ borderColor: 'var(--prg-band-b-border)' }}>
      <header><strong className="grow">{heading}</strong><span className="badge badge-warn">{INTEG.badge}</span></header>
      <div className="body">
        <div className="sec">{INTEG.reportLead(n)}</div>
        {integrity.findings.map((f, i) => (
          <div key={i} className="stack" style={{ gap: 4 }} data-testid="integrity-finding">
            <div><span className="field-label">{INTEG.found}</span><strong>{f.label}</strong></div>
            {f.line_refs.length > 0 && (
              <div className="row" style={{ flexWrap: 'wrap', gap: 4 }}>
                <span className="field-label" style={{ margin: 0 }}>{INTEG.lines}</span>
                {f.line_refs.map((ref) => <button key={ref} className="span-chip" onClick={() => onJump(refToLineId(ref))} title="Scroll the CV to this line">{spanLabel(refToLineId(ref))}</button>)}
              </div>
            )}
            <div><span className="field-label">{INTEG.done}</span>{f.action}</div>
          </div>
        ))}
        {review ? (
          <div className="missing" role="status" data-testid="integrity-reviewed">
            <strong>{review.decision === 'confirmed' ? INTEG.reviewedConfirmed : INTEG.reviewedCleared}</strong>
            <div className="muted num">{INTEG.reviewedBy(review.by, review.at.replace('T', ' ').slice(0, 16))}</div>
            {review.note && <div>“{review.note}”</div>}
          </div>
        ) : (
          <div className="stack" style={{ gap: 'var(--prg-space-2)' }}>
            <textarea className="textarea" rows={2} aria-label={INTEG.noteLabel} placeholder={INTEG.notePh} value={note} onChange={(e) => setNote(e.target.value)} />
            <div className="row" style={{ flexWrap: 'wrap' }}>
              <button className="btn btn-primary" disabled={busy} onClick={() => onReview('confirmed', note.trim())}>{INTEG.confirm}</button>
              <button className="btn btn-secondary" disabled={busy} onClick={() => onReview('cleared', note.trim())}>{INTEG.clear}</button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
