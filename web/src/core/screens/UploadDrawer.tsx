import { useEffect, useRef, useState } from 'react';
import { api, fire } from '../api';
import type { Estimate, Run, UploadSource } from '../types';
import type { AddStart, ListRunItem } from '../types.list';
import { useApp } from '../state';
import { Button, Drawer, ErrorState, Icon, Modal } from '../components/ui';
import { S } from '../strings';
import { LIST_DS } from '../strings/list';
import { fmtTime, usd } from '../util';
import { useWindow } from '../util.list';
import '../styles/list.css';

const ACCEPT = '.pdf,.docx,.txt,.md';
const FILE_H = 34;
const failed = (it: ListRunItem) => it.stage === 'failed' || it.ingest === 'needs_ocr' || it.ingest === 'failed';

/** DS ATS-AsyncBatchDrawer (480): pick files, watch the batch, end on `View ranked list` (contract C5, H6). */
export function UploadDrawer({ jobId, start, onClose, onDone, onShowFlagged, onLeave }: {
  jobId: string; start: AddStart; onClose: () => void; onDone: (r: Run) => void; onShowFlagged?: () => void;
  /** Closed while the batch still runs: the page keeps watching it. */
  onLeave?: (runId: string, total: number) => void;
}) {
  const { cfg, metrics, term } = useApp();
  const finops = cfg.ui.showRecruiterFinOpsPopups;
  const [runId, setRunId] = useState<string | null>(start.kind === 'run' ? start.runId : null);
  const [run, setRun] = useState<Run | null>(null);
  const [err, setErr] = useState(false);
  const [busy, setBusy] = useState(start.kind !== 'upload' && start.kind !== 'run');
  const [source, setSource] = useState<UploadSource>('external_direct');
  const [agency, setAgency] = useState('');
  const [over, setOver] = useState(false);
  const [gate, setGate] = useState<{ est: Estimate; files: File[] | null; fresh: number; cached: number } | null>(null);
  const [pulled, setPulled] = useState<number | null>(null); // applications received by an intake pull
  const fileRef = useRef<HTMLInputElement>(null);
  const t0 = useRef(Date.now());
  const startedAt = useRef(new Date());
  const last = useRef<(() => void) | null>(null);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  const startRun = async (files: File[] | null, src: UploadSource = source) => {
    setGate(null); setErr(false); setBusy(true);
    last.current = () => void startRun(files, src);
    try {
      const { run_id } = files ? await api.upload(jobId, files, src === 'external_direct' ? undefined : { source_type: src, agency: agency.trim() }) : await api.demoBatch(jobId);
      t0.current = Date.now(); startedAt.current = new Date(); setRunId(String(run_id));
    } catch { setErr(true); }
    setBusy(false);
  };
  const begin = async (files: File[] | null, src: UploadSource = source) => {
    if (finops && cfg.cost.cold_batch_modal_usd != null) {
      try {
        const est = await api.estimate(jobId, files?.length ?? 0, !files);
        const total = est.n_files ?? files?.length ?? 0;
        const fresh = est.cold_files ?? total;
        if (est.modal) { setBusy(false); setGate({ est, files, fresh, cached: Math.max(0, total - fresh) }); fire('guardrail.shown', { kind: 'cost_modal', job_id: jobId }); return; }
      } catch { /* no estimate: do not block the upload */ }
    }
    await startRun(files, src);
  };
  const pull = async () => {
    setErr(false); setBusy(true); last.current = () => void pull();
    try { const r = await api.pullIntake(jobId); setPulled(r.received); t0.current = Date.now(); startedAt.current = new Date(); setRunId(String(r.run_id)); }
    catch { setErr(true); }
    setBusy(false);
  };
  const begun = useRef(false); // dev StrictMode runs effects twice: one batch per open
  useEffect(() => {
    if (begun.current) return;
    begun.current = true;
    if (start.kind === 'files') void begin(start.files, 'external_direct');
    else if (start.kind === 'demo') void begin(null);
    else if (start.kind === 'pull') void pull();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!runId) return;
    let live = true; let finished = false;
    const tick = () => {
      api.run(runId).then((r) => {
        if (!live) return;
        setRun(r); setErr(false);
        if ((r.status === 'done' || r.status === 'partial') && !finished) { finished = true; clearInterval(t); doneRef.current(r); }
      }).catch(() => { if (live) { last.current = null; setErr(true); } });
    };
    tick();
    const t = setInterval(tick, 1000);
    return () => { live = false; clearInterval(t); };
  }, [runId]);

  const onFiles = (fl: FileList | null) => { if (fl && fl.length && !(source === 'external_agency' && !agency.trim())) void begin(Array.from(fl)); };
  const finished = run?.status === 'done' || run?.status === 'partial';
  const items = (run?.items ?? []) as ListRunItem[];
  const win = useWindow(items.length, FILE_H);
  const eta = run && run.done > 0 && !finished ? Math.max(1, Math.round((((Date.now() - t0.current) / 1000) / run.done) * (run.total - run.done))) : null;
  const pct = run && run.total ? Math.round((run.done / run.total) * 100) : finished ? 100 : 0;
  const cached = run?.cached ?? 0;
  const fresh = run?.fresh ?? Math.max(0, (run?.total ?? 0) - cached);
  const quota = metrics ? Math.max(0, metrics.budget.cap_usd - metrics.budget.spent_usd) : null;
  const picking = !runId && start.kind === 'upload';
  const statusTone = run?.status === 'done' ? 'ok' : run?.status === 'partial' ? 'warn' : '';
  const time = fmtTime(startedAt.current);
  const close = () => { if (runId && !finished && !err) onLeave?.(runId, run?.total ?? 0); onClose(); };

  const footer = picking
    ? <Button variant="primary" data-primary icon="upload" busy={busy} disabled={source === 'external_agency' && !agency.trim()} onClick={() => fileRef.current?.click()}>{S.chooseFiles}</Button>
    : <>
        <span className="jl-foot-note" data-ds="drawer-foot">{LIST_DS.drawerFoot}</span>
        <Button variant="primary" data-primary icon="list" disabled={!finished} onClick={close}>{S.viewList}</Button>
      </>;

  return (
    <Drawer title={S.addCvs} width={480} onClose={close} testId="drawer" footer={footer}
      meta={runId ? <time data-testid="run-meta" dateTime={time.dateTime} title={time.title}>{time.text}</time> : undefined}>
      <input ref={fileRef} type="file" multiple hidden accept={ACCEPT} onChange={(e) => { onFiles(e.target.files); e.target.value = ''; }} aria-label={S.chooseFiles} />
      {err && <ErrorState title={S.uploadErr} onRetry={last.current ?? undefined} />}
      {picking && !err && (
        <>
          <label className="field">
            <span className="field-label">{S.sourceLabel}</span>
            <select className="select" value={source} onChange={(e) => setSource(e.target.value as UploadSource)}>
              <option value="external_direct">{S.sourceDirect}</option>
              <option value="external_agency">{S.sourceAgency}</option>
              <option value="internal_bench">{term('internal', term('internal_source', S.tagInternal))}</option>
            </select>
          </label>
          {source === 'external_agency' && (
            <label className="field">
              <span className="field-label">{S.agencyName}</span>
              <input className="input" maxLength={80} value={agency} onChange={(e) => setAgency(e.target.value)} />
            </label>
          )}
          <div className={`jl-dropzone ${over ? 'over' : ''}`} data-testid="dropzone"
            onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); e.stopPropagation(); setOver(false); onFiles(e.dataTransfer.files); }}>
            <Icon name="upload" size={20} />
            <span>{S.dropHint}</span>
          </div>
        </>
      )}
      {!picking && !err && (
        <>
          <div className="jl-run-head">
            <span className="jl-count num grow" data-testid="run-count">{finished && run?.total === 0 && pulled !== null ? '' : S.parsedLine(run?.done ?? 0, run?.total ?? 0, eta)}</span>
            <span className={`jl-pill ${statusTone}`} data-ds="run-status" data-testid="run-status">{LIST_DS.runStatus[run?.status ?? 'queued'] ?? LIST_DS.runStatus.queued}</span>
          </div>
          <div className="jl-progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${pct}%` }} /></div>
          {run && run.total > 0 && (finops
            ? <div className="jl-split-line mono num" data-ds="run-split"><span>{LIST_DS.splitCached(cached)}</span><span>·</span><span>{LIST_DS.splitFresh(fresh, usd(run.cost_usd))}</span></div>
            : <div className="jl-split-line num">{S.splitQuiet(cached, fresh)}</div>)}
          {finished && pulled !== null && (
            <div className="jl-result num" role="status" data-testid="pull-result">
              <span className="grow">{pulled === 0 ? S.pullNone : S.pullDone(pulled, run?.flagged ?? 0)}</span>
              {pulled > 0 && (run?.flagged ?? 0) > 0 && onShowFlagged && <Button size="sm" icon="flag" onClick={onShowFlagged}>{S.showFlagged}</Button>}
            </div>
          )}
          {items.length > 0 && (
            <div className="jl-files" onScroll={win.onScroll} data-testid="run-files">
              <div style={{ paddingTop: win.padTop, paddingBottom: win.padBottom }}>
                {items.slice(win.start, win.end).map((it) => (
                  <div key={it.cv_id + it.filename}>
                    <div className="jl-file" data-testid="run-file">
                      <span className="mono grow" data-quote>{it.filename}</span>
                      <span className={`jl-pill ${failed(it) ? 'lock' : it.stage === 'scored' ? 'ok' : 'quiet'}`} data-ds="run-stage">{failed(it) ? LIST_DS.stage.failed : LIST_DS.stage[it.stage] ?? it.stage}</span>
                    </div>
                    {it.owned_until && <div className="jl-file-note"><div className="jl-inline agency num"><Icon name="briefcase" size={14} />{S.dupOwned(fmtTime(it.owned_until).text.split(',')[0])}</div></div>}
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
      {gate && (
        <Modal title={S.costTitle(gate.fresh)} blocking
          footer={<><Button onClick={() => { setGate(null); if (start.kind !== 'upload') onClose(); }}>{S.cancel}</Button><Button variant="primary" data-primary onClick={() => void startRun(gate.files)}><span data-ds="finops">{LIST_DS.confirmSpend}</span></Button></>}>
          <dl className="jl-facts num" data-testid="cost-gate">
            <dt>{S.costFresh}</dt><dd>{gate.fresh}</dd>
            <dt>{S.costCached}</dt><dd>{gate.cached}</dd>
            <dt>{S.costProjected}</dt><dd>{usd(gate.est.est_cost_usd)}</dd>
            {quota != null && <><dt>{S.costQuota}</dt><dd>{usd(quota, 0)}</dd></>}
          </dl>
        </Modal>
      )}
    </Drawer>
  );
}
