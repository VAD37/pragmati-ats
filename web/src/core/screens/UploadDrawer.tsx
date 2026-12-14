import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { Run } from '../types';
import { useApp } from '../state';
import { usd } from '../util';
import { DEG, S } from '../strings';

const STAGE: Record<string, string> = { queued: 'Queued', parsed: 'Parsed', redacted: 'Redacted', scored: 'Scored', failed: 'Parse Error — Manual Review' };

/** ATS-AsyncBatchDrawer: polls /api/runs/{id}. */
export function UploadDrawer({ runId, onClose, onDone }: { runId: string; onClose: () => void; onDone: (r: Run) => void }) {
  const { cfg, degraded } = useApp();
  const t0 = useRef(Date.now());
  const [run, setRun] = useState<Run | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    let live = true;
    let finished = false;
    const tick = () => {
      api.run(runId).then((r) => {
        if (!live) return;
        setRun(r); setErr(false);
        if ((r.status === 'done' || r.status === 'partial') && !finished) { finished = true; onDone(r); clearInterval(t); }
      }).catch(() => live && setErr(true));
    };
    tick();
    const t = setInterval(tick, 1000);
    return () => { live = false; clearInterval(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);
  const finished = run?.status === 'done' || run?.status === 'partial';
  const elapsed = (Date.now() - t0.current) / 1000;
  const eta = run && run.done > 0 && !finished ? Math.max(1, Math.round((elapsed / run.done) * (run.total - run.done))) : null;
  const needPerson = run?.items.filter((i) => i.ingest === 'needs_ocr' || i.stage === 'failed').length ?? 0;
  const pct = run && run.total ? Math.round((run.done / run.total) * 100) : 0;
  const label = !run ? 'Queued' : run.status === 'queued' ? 'Queued' : run.status === 'running' ? 'Streaming' : run.status === 'done' ? 'Completed' : 'Partial Failure';
  return (
    <aside className="drawer under-top" aria-label="Batch progress">
      <header>
        <h2 className="grow">Batch{run ? ` · ${run.total} CVs` : ''}</h2>
        <span className={`badge ${run?.status === 'done' ? 'badge-ok' : run?.status === 'partial' ? 'badge-warn' : 'badge-info'}`}>{label}</span>
        <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close batch drawer">Close</button>
      </header>
      <div className="body">
        {err && <div className="field-err">Lost contact with the batch. Retrying. Nothing was lost.</div>}
        <div className="progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${pct}%` }} /></div>
        <div className="num">{run ? `${run.done} / ${run.total} CVs scored${eta ? ` · ETA ~${eta} s` : ''}` : 'Waiting for the first file'}</div>
        {degraded && degraded.cause !== 'slow_ai' && <div className="sec" role="note">{DEG.pausedBatch.replace(' Continue?', '')}</div>}
        {cfg.ui.showRecruiterFinOpsPopups && run && <div className="mono num">{(run.fallbacks ?? 0) > 0 && run.fallbacks === run.total ? `${DEG.keywordScreened} (${usd(0)})` : `New · scored (${usd(run.cost_usd)})`}</div>}
        {run && needPerson > 0 && <div className="muted">{run.items.filter((i) => i.ingest === 'needs_ocr' || i.stage === 'failed').map((i) => `${i.filename} needs a person: no readable text, needs OCR or a human read`).join(' · ')}</div>}
        <div className="stack" style={{ gap: 0 }}>
          {run?.items.slice(0, 50).map((it) => (
            <div key={it.filename} className="ev-row">
              <div className="row"><span className="mono grow">{it.filename}</span><span className={`badge ${it.stage === 'failed' ? 'badge-d' : it.stage === 'scored' ? 'badge-ok' : 'badge-info'}`}>{it.stage === 'scored' && it.keyword_only ? DEG.keywordScreened : STAGE[it.stage] ?? it.stage}</span></div>
              {it.ingest === 'needs_ocr' && <span className="muted">Needs OCR or human read</span>}
            </div>
          ))}
        </div>
      </div>
      <footer className="stack" style={{ gap: 8 }}>
        <span>Results stream into the list. Safe to close or move on.</span>
        <button className={`btn ${finished ? 'btn-primary' : 'btn-secondary'}`} onClick={onClose}>{finished ? S.showList : S.close}</button>
      </footer>
    </aside>
  );
}
