import { useEffect, useState } from 'react';
import { api } from '../api';
import type { IntegrityReport } from '../types';
import { ErrorState } from '../components/ui';
import { INTEG } from '../strings';

/** "Flagged for review" view for one job, from GET /api/jobs/{id}/integrity. */
export function FlaggedPanel({ jobId, version, onOpen, onBack }: { jobId: string; version: number; onOpen: (cvId: string) => void; onBack: () => void }) {
  const [rep, setRep] = useState<IntegrityReport | null>(null);
  const [err, setErr] = useState(false);
  const load = () => { setErr(false); api.integrity(jobId).then(setRep).catch(() => setErr(true)); };
  useEffect(load, [jobId, version]); // eslint-disable-line react-hooks/exhaustive-deps
  if (err) return <ErrorState what={INTEG.panelErr} onRetry={load} />;
  if (!rep) return <div className="skel" />;
  return (
    <section aria-label={INTEG.panelTab} className="stack" data-testid="flagged-panel">
      <div className="row"><strong className="grow">{INTEG.panelTab}</strong><span className="muted num">{INTEG.panelCounts(rep.flagged.length, rep.reviewed, rep.cleared)}</span><button className="btn btn-ghost btn-sm" onClick={onBack}>{INTEG.backToList}</button></div>
      {rep.flagged.length === 0 && <div className="empty"><span>{INTEG.panelEmpty}</span></div>}
      <div className="stack" style={{ gap: 0 }}>
        {rep.flagged.map((r) => (
          <div key={r.cv_id} className="ev-row">
            <div className="row">
              <strong className="grow">{r.display_name}</strong>
              <span className="num mono">{r.band} · {r.score}</span>
              <span className={`badge ${r.reviewed ? '' : 'badge-warn'}`}>{r.reviewed ? (r.reviewed.decision === 'confirmed' ? INTEG.reviewedConfirmed : INTEG.reviewedCleared) : INTEG.pending}</span>
              <button className="btn btn-secondary btn-sm" onClick={() => onOpen(r.cv_id)}>{INTEG.open}</button>
            </div>
            <ul style={{ margin: 0, paddingLeft: 'var(--prg-space-4)' }}>{r.findings.map((f, i) => <li key={i}>{f.label} <span className="muted">· {f.action}</span></li>)}</ul>
          </div>
        ))}
      </div>
    </section>
  );
}
