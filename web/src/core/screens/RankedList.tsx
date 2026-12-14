import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api, fire } from '../api';
import type { Band, Job, JobSummary, Ranked, Row, Weights, Estimate } from '../types';
import { useApp } from '../state';
import { BandBadge, ErrorState, Modal, MustStrip, RowFlags } from '../components/ui';
import { useRailCollapse } from '../components/Shell';
import { usd } from '../util';
import { S } from '../strings';
import { UploadDrawer } from './UploadDrawer';
import { EvidencePane } from './EvidencePane';
import { ShortlistModal } from './ShortlistModal';

const BANDS: Band[] = ['A', 'B', 'C', 'D'];
const WLABEL: Record<keyof Weights, string> = { must_haves: 'Must-haves', years: 'Years', skills: 'Skills', nice: 'Nice-to-haves' };
const DEFAULT_W: Weights = { must_haves: 50, years: 20, skills: 20, nice: 10 };
const DEMO_BATCH_FILES = 120;

export function RankedList() {
  const { id = '' } = useParams();
  const { cfg, aiOff, term, showCost, metrics, toast } = useApp();
  const collapseRail = useRailCollapse();
  const [job, setJob] = useState<Job | null>(null);
  const [summary, setSummary] = useState<JobSummary | null>(null);
  const [data, setData] = useState<Ranked | null>(null);
  const [err, setErr] = useState(false);
  const [bands, setBands] = useState<Band[]>([]);
  const [q, setQ] = useState('');
  const [bench, setBench] = useState(false);
  const [w, setW] = useState<Weights>(DEFAULT_W);
  const [touched, setTouched] = useState(false);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [costGate, setCostGate] = useState<{ est: Estimate; files: File[] | null; fresh: number; total: number } | null>(null);
  const [shortlisting, setShortlisting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const seq = useRef(0);
  const viewed = useRef('');

  useEffect(() => {
    setJob(null); setData(null); setSel(new Set()); setOpen(null);
    api.job(id).then(setJob).catch(() => undefined);
    api.jobs().then((j) => setSummary(j.find((x) => x.id === id) ?? null)).catch(() => undefined);
  }, [id]);

  const oneBand = bands.length === 1 ? bands[0] : undefined;
  const load = useCallback(() => {
    const mine = ++seq.current;
    setErr(false);
    const query = { band: oneBand, q: q || undefined, include_bench: bench || undefined, ...(touched ? { w_must: w.must_haves, w_years: w.years, w_skills: w.skills, w_nice: w.nice } : {}) };
    api.ranked(id, query).then((r) => {
      if (mine !== seq.current) return;
      setData(r);
      if (!touched) setW(r.weights);
      if (viewed.current !== id) { viewed.current = id; fire('band.viewed', { job_id: id, rows: r.rows.length }); }
    }).catch(() => mine === seq.current && setErr(true));
  }, [id, oneBand, q, bench, w, touched]);
  useEffect(() => { const t = setTimeout(load, touched || q ? 200 : 0); return () => clearTimeout(t); }, [load, touched, q]);
  useEffect(() => { collapseRail(!!open); return () => collapseRail(false); }, [open, collapseRail]);

  const rows = useMemo(() => {
    const r = data?.rows ?? [];
    return bands.length > 1 ? r.filter((x) => bands.includes(x.band)) : r;
  }, [data, bands]);

  const toggleBand = (b: Band) => setBands((cur) => (cur.includes(b) ? cur.filter((x) => x !== b) : [...cur, b]));
  const setWeight = (k: keyof Weights, v: number) => { setTouched(true); setW({ ...w, [k]: v }); };

  const startRun = async (files: File[] | null) => {
    try {
      const { run_id } = files ? await api.upload(id, files) : await api.demoBatch(id);
      setCostGate(null); setRunId(run_id);
    } catch { toast('Upload failed. Nothing was lost; try again.', 'err'); }
  };
  const begin = async (files: File[] | null) => {
    const n = files ? files.length : DEMO_BATCH_FILES;
    if (cfg.cost.cold_batch_modal_usd != null) {
      try {
        const est = await api.estimate(id, n, !files);
        if (est.modal) { setCostGate({ est, files, fresh: est.cold_files ?? n, total: est.n_files ?? n }); fire('guardrail.shown', { kind: 'cost_modal', job_id: id }); return; }
      } catch { /* estimate unavailable: do not block the upload */ }
    }
    await startRun(files);
  };
  const onFiles = (fl: FileList | null) => { if (fl && fl.length) void begin(Array.from(fl)); };

  const quota = metrics ? Math.max(0, metrics.budget.cap_usd - metrics.budget.spent_usd) : null;
  const cached = showCost ? <span className="badge badge-ok num" title="Re-sorting uses cached facts">Cached ({usd(data?.cost_usd ?? 0)})</span> : <span className="muted row"><i className="dot" /> Instant Cached</span>;
  const benchLabel = term('internal_source', '');

  return (
    <div className="workspace">
      <div className="pane-list" style={{ flexBasis: open ? '60%' : '100%' }}>
        <div className="page-head">
          <div className="grow">
            <h1>{job?.title ?? summary?.title ?? 'Loading…'}</h1>
            <div className="muted">{term('unit', 'Unit')}: {job?.unit ?? summary?.unit ?? '--'} · <span className="num">{summary?.cv_count ?? rows.length}</span> CVs · criteria confirmed</div>
          </div>
          <button className="btn btn-primary" disabled={!sel.size} onClick={() => setShortlisting(true)}>{sel.size ? S.shortlistCount(sel.size) : S.shortlist}</button>
        </div>

        <div className={`dropzone ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(e.dataTransfer.files); }}>
          <span className="grow">{S.dropHint}</span>
          <input ref={fileRef} type="file" multiple hidden accept=".pdf,.docx,.txt,.md" onChange={(e) => { onFiles(e.target.files); e.target.value = ''; }} aria-label="Choose CV files" />
          <button className="btn btn-secondary" onClick={() => fileRef.current?.click()}>{S.chooseFiles}</button>
          <button className="btn btn-secondary" onClick={() => void begin(null)}>{S.demoBatch}</button>
        </div>

        <div className="toolbar" role="group" aria-label="Filters">
          {BANDS.map((b) => <button key={b} className="chip" aria-pressed={bands.includes(b)} onClick={() => toggleBand(b)}>Band {b}{summary ? <span className="num muted">{summary.band_counts[b]}</span> : null}</button>)}
          {benchLabel && <button className="chip" aria-pressed={bench} onClick={() => setBench(!bench)}>Include {benchLabel.replace(/ \(.*\)/, '')} Roll-Offs</button>}
          <input className="input" placeholder="Search by name" aria-label="Search" value={q} onChange={(e) => setQ(e.target.value)} />
          <span className="grow" />
          {cached}
        </div>

        <div className="weights" role="group" aria-label="Score weights">
          {(Object.keys(WLABEL) as (keyof Weights)[]).map((k) => (
            <label key={k}><span className="row"><span className="grow">{WLABEL[k]}</span><span className="num">{w[k]}</span></span>
              <input type="range" min={0} max={100} step={5} value={w[k]} onChange={(e) => setWeight(k, Number(e.target.value))} aria-label={`${WLABEL[k]} weight`} /></label>
          ))}
          {touched && <button className="btn btn-ghost btn-sm" onClick={() => { setTouched(false); setW(DEFAULT_W); }}>Reset weights</button>}
        </div>

        <div className="table-wrap">
          {err ? <ErrorState what="The ranked list failed to load" onRetry={load} /> : (
            <table className="grid">
              <thead>
                <tr>
                  <th style={{ width: 32 }}><span className="sr">Select</span></th><th>Candidate</th>
                  <th className={aiOff ? 'muted-col' : ''}>Band and score</th><th>Reason</th><th>Must-haves</th><th><span className="sr">Open</span></th>
                </tr>
              </thead>
              <tbody>
                {!data && [0, 1, 2, 3, 4, 5].map((i) => <tr key={i}><td colSpan={6}><div className="skel" /></td></tr>)}
                {data && rows.slice(0, 50).map((r) => <RowView key={r.cv_id} r={r} aiOff={aiOff} selected={sel.has(r.cv_id)} open={open === r.cv_id}
                  onOpen={() => setOpen(r.cv_id)} onCheck={(on) => setSel((s) => { const n = new Set(s); if (on) n.add(r.cv_id); else n.delete(r.cv_id); return n; })} />)}
              </tbody>
            </table>
          )}
          {data && rows.length === 0 && !err && (
            <div className="empty">
              <span>{data.rows.length === 0 && !bands.length && !q ? S.noCvs : S.noMatch}</span>
              <button className="btn btn-primary" onClick={() => void begin(null)}>{S.demoBatch}</button>
            </div>
          )}
        </div>
        {data && rows.length > 50 && <div className="muted" style={{ marginTop: 8 }}>Showing the first 50 of <span className="num">{rows.length}</span>. Use filters to narrow.</div>}
      </div>

      {open && <EvidencePane cvId={open} jobId={id} onClose={() => setOpen(null)} onChanged={load} />}
      {runId && <UploadDrawer runId={runId} onClose={() => setRunId(null)} onDone={load} />}

      {costGate && (
        <Modal title="Confirm batch spend" blocking
          footer={<><button className="btn btn-secondary" onClick={() => setCostGate(null)}>{S.cancel}</button><button className="btn btn-primary" onClick={() => void startRun(costGate.files)}>{S.confirmSpend}</button></>}>
          <p>This batch has not been scored before, so the AI will read every file once. Re-sorting afterwards is free.</p>
          <table className="grid" style={{ width: '100%' }}>
            <tbody>
              <tr style={{ cursor: 'default' }}><td>Fresh CVs</td><td className="r num">{costGate.fresh}</td></tr>
              <tr style={{ cursor: 'default' }}><td>Cached CVs</td><td className="r num">{costGate.total - costGate.fresh}</td></tr>
              <tr style={{ cursor: 'default' }}><td>Projected batch cost</td><td className="r num"><strong>{usd(costGate.est.est_cost_usd)}</strong></td></tr>
              <tr style={{ cursor: 'default' }}><td>Quota left this month</td><td className="r num">{usd(quota)}</td></tr>
            </tbody>
          </table>
        </Modal>
      )}
      {shortlisting && <ShortlistModal jobId={id} rows={(data?.rows ?? []).filter((r) => sel.has(r.cv_id))} onClose={() => { setShortlisting(false); setSel(new Set()); }} />}
    </div>
  );
}

function RowView({ r, aiOff, selected, open, onOpen, onCheck }: { r: Row; aiOff: boolean; selected: boolean; open: boolean; onOpen: () => void; onCheck: (on: boolean) => void }) {
  const manual = r.screened_by === 'needs_person' || r.flags.includes('needs_ocr');
  const band = r.overridden_band ?? r.band;
  return (
    <tr className={open ? 'sel' : ''} onClick={onOpen}>
      <td onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={selected} onChange={(e) => onCheck(e.target.checked)} aria-label={`Select ${r.display_name}`} /></td>
      <td><div className="name-cell"><strong>{r.display_name}</strong><RowFlags row={r} /></div></td>
      <td className={aiOff && !manual ? 'muted-col' : ''}>
        <BandBadge band={band} score={r.score} manual={manual} />{r.overridden_band && <span className="badge" title={`Original ${r.band}`} style={{ marginLeft: 4 }}>was {r.band}</span>}
      </td>
      <td className="reason" title={r.reason}>{r.reason}</td>
      <td><MustStrip verdicts={r.must_haves} /></td>
      <td><button className="btn btn-ghost btn-sm" onClick={onOpen}>{S.openEvidence}</button></td>
    </tr>
  );
}
