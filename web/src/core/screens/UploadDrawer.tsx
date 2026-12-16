import { useEffect, useRef, useState } from 'react';
import { poll } from '../poll';
import { api, ApiError, fire } from '../api';
import type { Estimate, Run, UploadSource } from '../types';
import type { AddStart, ListRunItem } from '../types.list';
import type { Batch, ImportSource } from '../types.imports';
import { importsApi } from '../api.imports';
import { useApp } from '../state';
import { Button, Drawer, ErrorState, Icon, Modal } from '../components/ui';
import { S } from '../strings';
import { LIST_DS } from '../strings/list';
import { fmtTime, srcName, usd } from '../util';
import { useWindow } from '../util.list';
import '../styles/list.css';
import '../styles/imports.css';

const ACCEPT = '.pdf,.docx,.txt,.md,.zip';
const FILE_H = 34;
const failed = (it: ListRunItem) => it.stage === 'failed' || it.ingest === 'failed';

/** DS ATS-AsyncBatchDrawer (480), as `Import CVs`: drop files or a .zip, import from a source, read recent imports; then watch the batch
 * and end on `View ranked list` (contract C5, H6). */
export function UploadDrawer({ jobId, start, demo = false, onClose, onDone, onShowFlagged, onLeave }: {
  jobId: string; start: AddStart; onClose: () => void; onDone: (r: Run) => void; onShowFlagged?: () => void;
  /** The job has a demo batch: offered as one more source row. */
  demo?: boolean;
  /** Closed while the batch still runs: the page keeps watching it. */
  onLeave?: (runId: string, total: number) => void;
}) {
  const { cfg, metrics, term, session } = useApp();
  const finops = cfg.ui.showRecruiterFinOpsPopups;
  const engineer = session.role === 'fde'; // cache and cost lines are for the engineer role only
  const [runId, setRunId] = useState<string | null>(start.kind === 'run' ? start.runId : null);
  const [run, setRun] = useState<Run | null>(null);
  const [err, setErr] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState(false);
  const [history, setHistory] = useState(false);
  const [busy, setBusy] = useState(start.kind !== 'upload' && start.kind !== 'run');
  const [source, setSource] = useState<UploadSource>('external_direct');
  const [agency, setAgency] = useState('');
  const [over, setOver] = useState(false);
  const [gate, setGate] = useState<{ est: Estimate; files: File[] | null; src: UploadSource; total: number } | null>(null);
  const [pulled, setPulled] = useState<number | null>(null); // applications received by an intake pull or a source import
  const [skipped, setSkipped] = useState<{ file: string; reason: string }[]>([]); // files a .zip held that are not CVs, with the API's reason
  const [srcs, setSrcs] = useState<ImportSource[] | null>(null);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [srcErr, setSrcErr] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const t0 = useRef(Date.now());
  const startedAt = useRef(new Date());
  const last = useRef<(() => void) | null>(null);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  const uploadError = (error: unknown) => {
    setErr(true); setBusy(false);
    if (error instanceof ApiError && error.status === 400) {
      try { setSkipped(JSON.parse(error.message).detail?.skipped ?? []); } catch { /* plain HTTP error */ }
    }
  };
  const origin = (src: UploadSource) => src === 'external_direct' ? undefined : { source_type: src, agency: agency.trim() };
  const startRun = async (files: File[] | null, src: UploadSource = source, confirmation?: string) => {
    setGate(null); setErr(false); setBusy(true);
    last.current = () => void begin(files, src);
    try {
      const r = files ? await api.upload(jobId, files, origin(src), confirmation) : await api.demoBatch(jobId, confirmation);
      const { run_id } = r; setSkipped((r as { skipped?: { file: string; reason: string }[] }).skipped ?? []);
      t0.current = Date.now(); startedAt.current = new Date(); setRunId(String(run_id));
    } catch (e) {
      if (e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 408) uploadError(e);
      else {
        // The server may have accepted the files. Show receipts instead of replaying the POST.
        last.current = null;
        setHistory(true); setUnconfirmed(true);
      }
    }
    setBusy(false);
  };
  const begin = async (files: File[] | null, src: UploadSource = source) => {
    setBusy(true); setErr(false); setSkipped([]); setPulled(null);
    last.current = () => void begin(files, src);
    if (finops && cfg.cost.cold_batch_modal_usd != null) {
      try {
        const est = files ? await api.previewUpload(jobId, files, origin(src)) : await api.estimate(jobId, 0, true);
        if (est.modal) {
          setBusy(false); setGate({ est, files, src, total: est.n_files ?? files?.length ?? 0 });
          fire('guardrail.shown', { kind: 'cost_modal', job_id: jobId });
          return;
        }
      } catch (e) { uploadError(e); return; }
    }
    await startRun(files, src);
  };
  const pull = async () => {
    setErr(false); setBusy(true); last.current = () => void pull();
    try { const r = await api.pullIntake(jobId); setPulled(r.received);
      if (r.run_id != null) { t0.current = Date.now(); startedAt.current = new Date(); setRunId(String(r.run_id)); }
      else setSrcs((xs) => xs?.map((x) => x.key === 'jobboard' ? { ...x, waiting: 0 } : x) ?? xs); }
    catch { setErr(true); }
    setBusy(false);
  };
  const fromSource = async (key: string) => {
    if (key === 'demo') { await begin(null); return; }
    if (key === 'jobboard') { await pull(); return; } // the feed keeps its own route and events
    setErr(false); setBusy(true); last.current = () => void fromSource(key);
    try {
      const r = await importsApi.start(jobId, key);
      if (r.batch_id == null) { setPulled(0); setSrcs((xs) => xs?.map((x) => (x.key === key ? { ...x, waiting: 0 } : x)) ?? xs); }
      else { setPulled(r.n); t0.current = Date.now(); startedAt.current = new Date(); setRunId(String(r.batch_id)); }
    } catch { setErr(true); }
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
    const stop = poll(() => api.run(runId).then((r) => {
      if (!live) return;
      setRun(r); setErr(false);
      if ((r.status === 'done' || r.status === 'partial') && !finished) { finished = true; stop(); doneRef.current(r); }
    }).catch(() => { if (live) { last.current = null; setErr(true); } }), 1500);
    return () => { live = false; stop(); };
  }, [runId]);

  const picking0 = !runId && (start.kind === 'upload' || pulled === 0 || history);
  const runningRef = useRef(false);
  runningRef.current = batches.some((b) => !b.finished_at);
  useEffect(() => { // the source rows and recent imports, live while a batch runs
    if (!picking0) return;
    let live = true;
    const load = () => Promise.all([importsApi.sources(jobId), importsApi.batches(jobId)])
      .then(([s, b]) => { if (live) { setSrcs(s); setBatches(b); setSrcErr(false); } }).catch(() => { if (live) setSrcErr(true); });
    let first = true;
    const stop = poll(() => { const go = first || runningRef.current || unconfirmed; first = false; return go ? load() : null; }, 2000);
    return () => { live = false; stop(); };
  }, [jobId, picking0, unconfirmed]);

  const onFiles = (fl: FileList | null) => { if (!busy && fl && fl.length && !(source === 'external_agency' && !agency.trim())) void begin(Array.from(fl)); };
  const finished = run?.status === 'done' || run?.status === 'partial';
  const items = (run?.items ?? []) as ListRunItem[];
  const failures = items.filter(failed).length;
  const noText = items.filter((i) => i.ingest === 'needs_ocr' && i.stage === 'scored').length;
  const imported = items.filter((i) => i.stage === 'scored' && !failed(i)).length;
  const counts = new Map<string, number>();
  for (const item of items) counts.set(item.filename, (counts.get(item.filename) ?? 0) + 1);
  const win = useWindow(items.length, FILE_H);
  const eta = run && run.done > 0 && !finished ? Math.max(1, Math.round((((Date.now() - t0.current) / 1000) / run.done) * (run.total - run.done))) : null;
  const pct = run && run.total ? Math.round((run.done / run.total) * 100) : finished ? 100 : 0;
  const cached = run?.cached ?? 0;
  const fresh = run?.fresh ?? Math.max(0, (run?.total ?? 0) - cached);
  const quota = metrics ? Math.max(0, metrics.budget.cap_usd - metrics.budget.spent_usd) : null;
  const picking = picking0;
  const rows = [...(srcs ?? []).filter((x) => x.key !== 'upload'), ...(demo ? [{ key: 'demo', label: S.imDemo, waiting: null, last_pull_at: null }] : [])];
  const srcLabel = (b: Batch) => (b.source === 'upload' ? S.imUpload : srcName(b.label || b.source));
  const statusTone = run?.status === 'done' ? 'ok' : run?.status === 'partial' ? 'warn' : '';
  const time = fmtTime(startedAt.current);
  const close = () => { if (runId && !finished && !err) onLeave?.(runId, run?.total ?? 0); onClose(); };

  const openBatch = (batch: Batch) => {
    startedAt.current = new Date(batch.started_at);
    t0.current = startedAt.current.getTime();
    setHistory(true); setUnconfirmed(false); setSkipped([]); setPulled(batch.source === 'upload' ? null : batch.total);
    setRun(null); setRunId(String(batch.id));
  };
  const back = () => {
    setErr(false); setHistory(true); setUnconfirmed(false); setSkipped([]); setPulled(null); setRun(null); setRunId(null);
  };
  const footer = unconfirmed ? <Button variant="primary" data-primary onClick={back}>{S.back}</Button> : picking
    ? <Button variant="primary" data-primary icon="upload" busy={busy} disabled={source === 'external_agency' && !agency.trim()} onClick={() => fileRef.current?.click()}>{S.chooseFiles}</Button>
    : <>
        {(finished || err) && <Button onClick={back}>{S.imRecent}</Button>}
        <Button variant="primary" data-primary icon="list" disabled={!finished} onClick={close}>{S.viewList}</Button>
      </>;

  return (
    <Drawer title={S.addCvs} width={480} onClose={close} testId="drawer" footer={footer}
      meta={runId ? <time data-testid="run-meta" dateTime={time.dateTime} title={time.title}>{time.text}</time> : undefined}>
      <input ref={fileRef} type="file" multiple hidden accept={ACCEPT} onChange={(e) => { onFiles(e.target.files); e.target.value = ''; }} aria-label={S.chooseFiles} />
      {err && <ErrorState title={S.uploadErr} onRetry={last.current ?? undefined} />}
      {skipped.length > 0 && <div className="jl-split-line num" data-testid="zip-skipped">{S.imSkipped(skipped.length)}{skipped.map((x, i) => <div key={i} data-testid="skipped-file"><span className="mono" data-quote>{x.file}</span> · {x.reason}</div>)}</div>}
      {picking && pulled === 0 && <div role="status" data-testid="pull-result">{S.pullNone}</div>}
      {picking && !err && (
        <>
          {unconfirmed ? <div role="alert">{S.imUnknown}</div> : <>
          <label className="field">
            <span className="field-label">{S.sourceLabel}</span>
            <select className="select" disabled={busy} value={source} onChange={(e) => setSource(e.target.value as UploadSource)}>
              <option value="external_direct">{S.sourceDirect}</option>
              <option value="external_agency">{S.sourceAgency}</option>
              <option value="internal_bench">{term('internal', term('internal_source', S.tagInternal))}</option>
            </select>
          </label>
          {source === 'external_agency' && (
            <label className="field">
              <span className="field-label">{S.agencyName}</span>
              <input className="input" maxLength={80} disabled={busy} value={agency} onChange={(e) => setAgency(e.target.value)} />
            </label>
          )}
          <div className={`jl-dropzone ${over ? 'over' : ''}`} data-testid="dropzone"
            onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); e.stopPropagation(); setOver(false); onFiles(e.dataTransfer.files); }}>
            <Icon name="upload" size={20} />
            <span>{busy ? S.imCheck : S.imDrop}</span>
            {cfg.upload_limits && <span className="im-fact">{S.imLimits(cfg.upload_limits.max_files, cfg.upload_limits.max_bytes / 1024 ** 2)}</span>}
          </div>
          </>}
          {srcErr && <ErrorState title={S.imErr} />}
          {!unconfirmed && rows.length > 0 && (
            <section className="im-sec" data-testid="import-sources" aria-label={S.imSources}>
              <h3 className="field-label">{S.imSources}</h3>
              {rows.map((x) => (
                <div key={x.key} className="im-row" data-testid="import-source">
                  <span className="grow im-label">{srcName(x.label)}</span>
                  {x.waiting != null && <span className="num im-fact">{S.imWaiting(x.waiting)}</span>}
                  <Button size="sm" icon="download" busy={busy} disabled={x.waiting === 0} onClick={() => void fromSource(x.key)}>{S.imImport}</Button>
                </div>
              ))}
            </section>
          )}
          {srcs && (
            <section className="im-sec" data-testid="recent-imports" aria-label={S.imRecent}>
              <h3 className="field-label">{S.imRecent}</h3>
              {batches.length === 0 && <span className="im-fact">{S.imNone}</span>}
              {batches.map((b) => {
                const t = fmtTime(new Date(b.started_at));
                const running = !b.finished_at;
                return (
                  <div key={b.id} className="im-batch" data-testid="import-batch">
                    <div className="im-row"><span className="grow im-label">{srcLabel(b)}</span><time className="num im-fact" dateTime={t.dateTime} title={t.title}>{t.text}</time>
                      <button type="button" disabled={busy} className="im-link" onClick={() => openBatch(b)}>{S.imFiles}</button>
                    </div>
                    <div className="im-facts num">
                      <span data-ds="run-status">{LIST_DS.runStatus[b.status]}</span>
                      {b.failed > 0 && <strong>{S.imFailed(b.failed)}</strong>}
                    </div>
                    {running
                      ? <div className="im-row num"><div className="jl-progress grow" role="progressbar" aria-valuenow={b.done} aria-valuemin={0} aria-valuemax={b.total}><i style={{ width: `${b.total ? Math.round((b.done / b.total) * 100) : 0}%` }} /></div><span className="im-fact">{S.imRunning(b.done, b.total)}</span></div>
                      : <div className="im-facts num">
                          <span>{S.imScored(b.scored)}</span><span>{S.imDup(b.duplicates)}</span><span>{S.imNoText(b.no_text)}</span>
                          {b.flagged > 0 && onShowFlagged ? <button type="button" className="im-link" onClick={onShowFlagged}>{S.imFlagged(b.flagged)}</button> : <span>{S.imFlagged(b.flagged)}</span>}
                        </div>}
                  </div>
                );
              })}
            </section>
          )}
        </>
      )}
      {!picking && busy && <div role="status">{S.imCheck}</div>}
      {!picking && !err && !busy && !gate && (
        <>
          <div className="jl-run-head">
            <span className="jl-count num grow" data-testid="run-count">{finished ? [S.imScored(imported - noText), noText ? S.imNoText(noText) : '', failures ? S.imFailed(failures) : ''].filter(Boolean).join(' · ') : S.parsedLine(run?.done ?? 0, run?.total ?? 0, eta)}</span>
            <span className={`jl-pill ${statusTone}`} data-ds="run-status" data-testid="run-status">{LIST_DS.runStatus[run?.status ?? 'queued'] ?? LIST_DS.runStatus.queued}</span>
          </div>
          <div className="jl-progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${pct}%` }} /></div>
          {run && run.total > 0 && engineer && (finops
            ? <div className="jl-split-line mono num" data-ds="run-split"><span>{LIST_DS.splitCached(cached)}</span><span>·</span><span>{LIST_DS.splitFresh(fresh, usd(run.cost_usd))}</span></div>
            : <div className="jl-split-line num">{S.splitQuiet(cached, fresh)}</div>)}
          {finished && failures > 0 && <strong role="alert">{pulled === null ? S.imRetryFiles : S.imRetrySource}</strong>}
          {finished && pulled !== null && (
            <div className="jl-result num" role="status" data-testid="pull-result">
              <span className="grow">{pulled === 0 ? S.pullNone : S.pullDone(imported, run?.flagged ?? 0)}</span>
              {pulled > 0 && (run?.flagged ?? 0) > 0 && onShowFlagged && <Button size="sm" icon="flag" onClick={onShowFlagged}>{S.showFlagged}</Button>}
            </div>
          )}
          {items.length > 0 && (
            <div className="jl-files" onScroll={win.onScroll} data-testid="run-files">
              <div style={{ paddingTop: win.padTop, paddingBottom: win.padBottom }}>
                {items.slice(win.start, win.end).map((it, i) => (
                  <div key={it.item_id ?? win.start + i}>
                    <div className="jl-file" data-testid="run-file">
                      <span className="mono grow" title={it.filename} data-quote>{(counts.get(it.filename) ?? 0) > 1 && `#${win.start + i + 1} · `}{it.filename}</span>
                      <span className={`jl-pill ${failed(it) ? 'lock' : it.ingest === 'needs_ocr' ? 'warn' : it.stage === 'scored' ? 'ok' : 'quiet'}`} data-ds="run-stage">{failed(it) ? S.imFailure : it.ingest === 'needs_ocr' ? S.noText : LIST_DS.stage[it.stage] ?? it.stage}</span>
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
        <Modal title={S.imTotal(gate.total)} blocking
          footer={<><Button onClick={() => { setGate(null); if (start.kind !== 'upload') onClose(); }}>{S.cancel}</Button><Button variant="primary" data-primary onClick={() => void startRun(gate.files, gate.src, gate.est.confirmation)}><span data-ds="finops">{LIST_DS.confirmSpend}</span></Button></>}>
          <dl className="jl-facts num" data-testid="cost-gate">
            <dt>{S.costFresh}</dt><dd>{gate.est.cold_files}</dd>
            <dt>{S.costCached}</dt><dd>{gate.est.cached_files ?? 0}</dd>
            {!!gate.est.manual_files && <><dt>{S.imManual}</dt><dd>{gate.est.manual_files}</dd></>}
            {!!gate.est.skipped?.length && <><dt>{S.imSkip}</dt><dd>{gate.est.skipped.length}</dd></>}
            <dt>{S.costProjected}</dt><dd>{usd(gate.est.est_cost_usd, 4)}</dd>
            {gate.est.run_limit_usd != null && <><dt>{S.imCap}</dt><dd>{usd(gate.est.run_limit_usd, 3)}</dd></>}
            {quota != null && <><dt>{S.costQuota}</dt><dd>{usd(quota, 0)}</dd></>}
          </dl>
        </Modal>
      )}
    </Drawer>
  );
}
