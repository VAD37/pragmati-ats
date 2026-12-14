import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api, fire } from '../api';
import type { Band, Job, JobSummary, Ranked, Row, Weights, Estimate } from '../types';
import { useApp } from '../state';
import { BandBadge, ErrorState, Modal, MustStrip, RowFlags } from '../components/ui';
import { useCrumbTitle, useRailCollapse } from '../components/Shell';
import { stripReason, usd } from '../util';
import { S } from '../strings';
import { UploadDrawer } from './UploadDrawer';
import { EvidencePane } from './EvidencePane';
import { ShortlistModal } from './ShortlistModal';

const BANDS: Band[] = ['A', 'B', 'C', 'D'];
const WLABEL: Record<keyof Weights, string> = { must_haves: 'Must-haves', years: 'Years', skills: 'Skills', nice: 'Nice-to-haves' };
/** Band A rows that can go out without a second look (screens.md section 1). */
const BLOCKING = ['assessment_failed', 'pod_lock', 'needs_ocr', 'duplicate'];
const preTick = (r: Row) => (r.overridden_band ?? r.band) === 'A' && !r.flags.some((f) => BLOCKING.includes(f));
const DEFAULT_W: Weights = { must_haves: 50, years: 20, skills: 20, nice: 10 };

export function RankedList() {
  const { id = '' } = useParams();
  const { cfg, aiOff, term, metrics, toast, canInspect } = useApp();
  const collapseRail = useRailCollapse();
  const setCrumb = useCrumbTitle();
  const [job, setJob] = useState<Job | null>(null);
  const [summary, setSummary] = useState<JobSummary | null>(null);
  const [data, setData] = useState<Ranked | null>(null);
  const [err, setErr] = useState(false);
  const [bands, setBands] = useState<Band[]>([]);
  const [q, setQ] = useState('');
  const [bench, setBench] = useState(false);
  const [w, setW] = useState<Weights>(DEFAULT_W);
  const [touched, setTouched] = useState(false);
  const [picked, setPicked] = useState<Set<string> | null>(null); // null = untouched: Band A is ticked
  const [open, setOpen] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [costGate, setCostGate] = useState<{ est: Estimate; files: File[] | null; fresh: number; total: number } | null>(null);
  const [shortlisting, setShortlisting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const seq = useRef(0);
  const touchedRef = useRef(false); // local slider state is authoritative once the user has moved one
  const viewed = useRef('');

  useEffect(() => {
    setJob(null); setData(null); setPicked(null); setOpen(null); touchedRef.current = false; setTouched(false);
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
      if (!touchedRef.current) setW((cur) => (JSON.stringify(cur) === JSON.stringify(r.weights) ? cur : r.weights)); // same object -> no reload loop
      if (viewed.current !== id) { viewed.current = id; fire('band.viewed', { job_id: id, rows: r.rows.length }); }
    }).catch(() => mine === seq.current && setErr(true));
  }, [id, oneBand, q, bench, w, touched]);
  useEffect(() => { const t = setTimeout(load, touched || q ? 200 : 0); return () => clearTimeout(t); }, [load, touched, q]);
  useEffect(() => { collapseRail(!!open); return () => collapseRail(false); }, [open, collapseRail]);

  const rows = useMemo(() => {
    const r = data?.rows ?? [];
    return bands.length > 1 ? r.filter((x) => bands.includes(x.band)) : r;
  }, [data, bands]);

  useEffect(() => { const t = job?.title ?? summary?.title ?? null; setCrumb(t); return () => setCrumb(null); }, [job, summary, setCrumb]);
  const sel = useMemo(() => picked ?? new Set((data?.rows ?? []).filter(preTick).map((r) => r.cv_id)), [picked, data]);
  const setSel = (f: (s: Set<string>) => Set<string>) => setPicked(f(sel));
  const bandA = (data?.rows ?? []).filter(preTick).length;
  const benchN = (data?.rows ?? []).filter((r) => r.flags.includes('bench')).length;

  const toggleBand = (b: Band) => setBands((cur) => (cur.includes(b) ? cur.filter((x) => x !== b) : [...cur, b]));
  const setWeight = (k: keyof Weights, v: number) => { touchedRef.current = true; seq.current++; setTouched(true); setW({ ...w, [k]: v }); };

  const startRun = async (files: File[] | null) => {
    try {
      const { run_id } = files ? await api.upload(id, files) : await api.demoBatch(id);
      setCostGate(null); setRunId(run_id);
    } catch { toast(S.uploadErr, 'err'); }
  };
  const begin = async (files: File[] | null) => {
    // Only a tenant whose config asks for the cold-batch modal is estimated. The demo batch is sized by the API (demo_batch: true), never by a number typed here.
    if (cfg.cost.cold_batch_modal_usd != null) {
      try {
        const est = await api.estimate(id, files?.length ?? 0, !files);
        const total = est.n_files ?? files?.length ?? 0;
        if (est.modal) { setCostGate({ est, files, fresh: est.cold_files ?? total, total }); fire('guardrail.shown', { kind: 'cost_modal', job_id: id }); return; }
      } catch { /* estimate unavailable: do not block the upload */ }
    }
    await startRun(files);
  };
  const onFiles = (fl: FileList | null) => { if (fl && fl.length) void begin(Array.from(fl)); };

  const quota = metrics ? Math.max(0, metrics.budget.cap_usd - metrics.budget.spent_usd) : null;
  const cached = cfg.ui.showRecruiterFinOpsPopups ? <span className="badge badge-ok num" title="Re-sorting uses cached facts">Cached ({usd(data?.cost_usd ?? 0)})</span> : <span className="muted row"><i className="dot" /> Instant Cached</span>;
  const benchLabel = term('bench_chip', '');

  return (
    <div className="workspace">
      <div className="pane-list" style={{ flexBasis: open ? '60%' : '100%' }}>
        <div className="page-head">
          <div className="grow">
            <h1>{job?.title ?? summary?.title ?? S.loading}</h1>
            <div className="muted">{term('unit', 'Unit')}: {job?.unit ?? summary?.unit ?? '--'} · <span className="num">{summary?.cv_count ?? rows.length}</span> CVs{job?.confirmed !== false && ' · Criteria confirmed'}
              {summary && <span className="num"> · {BANDS.map((b) => `${b} ${summary.band_counts[b]}`).join(' · ')}</span>}</div>
            {picked === null && bandA > 0 && <div className="sec" role="status">{S.bandA(bandA)}</div>}
          </div>
          <div className="stack" style={{ alignItems: 'flex-end', gap: 2 }}>
            <button className="btn btn-primary" disabled={!sel.size} onClick={() => setShortlisting(true)}>{S.sendCount(term('send_shortlist', S.send), sel.size)}</button>
            {!sel.size && <span className="muted">{S.tickToSend}</span>}
          </div>
        </div>

        <div className={`dropzone ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(e.dataTransfer.files); }}>
          <span className="grow">{S.dropHint}</span>
          <input ref={fileRef} type="file" multiple hidden accept=".pdf,.docx,.txt,.md" onChange={(e) => { onFiles(e.target.files); e.target.value = ''; }} aria-label="Choose CV files" />
          <button className="btn btn-secondary" onClick={() => fileRef.current?.click()}>{S.chooseFiles}</button>
          {canInspect && summary?.demo_batch_size !== 0 && <button className="btn btn-ghost" onClick={() => void begin(null)}>{S.demoBatch}</button>}
        </div>

        <div className="toolbar" role="group" aria-label="Filters">
          {BANDS.map((b) => <button key={b} className="chip" aria-pressed={bands.includes(b)} onClick={() => toggleBand(b)}>Band {b}{summary ? <span className="num muted">{summary.band_counts[b]}</span> : null}</button>)}
          {benchLabel && <button className="chip" aria-pressed={bench} onClick={() => setBench(!bench)}>{benchLabel}{bench ? ` (${benchN})` : ''}</button>}
          <input className="input" placeholder={S.searchPh} aria-label="Search" value={q} onChange={(e) => setQ(e.target.value)} />
          <span className="grow" />
          {cached}
        </div>

        <div className="weights" role="group" aria-label="Score weights">
          {(Object.keys(WLABEL) as (keyof Weights)[]).map((k) => (
            <label key={k}><span className="row"><span className="grow">{WLABEL[k]}</span><span className="num">{w[k]}</span></span>
              <input type="range" min={0} max={100} step={5} value={w[k]} onChange={(e) => setWeight(k, Number(e.target.value))} aria-label={`${WLABEL[k]} weight`} /></label>
          ))}
          {touched && <button className="btn btn-ghost btn-sm" onClick={() => { touchedRef.current = false; seq.current++; setTouched(false); setW(DEFAULT_W); }}>{S.resetWeights}</button>}
        </div>

        <div className="table-wrap">
          {err ? <ErrorState what={S.rankedErr} onRetry={load} /> : (
            <table className="grid">
              <thead>
                <tr>
                  <th style={{ width: 32 }}><span className="sr">Select</span></th><th>Candidate</th>
                  <th className={aiOff ? 'muted-col' : ''}>Band · score</th><th>Why (from the CV)</th><th>Must-haves</th><th><span className="sr">Open</span></th>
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
              {data.rows.length === 0 && !bands.length && !q ? (
                <><span>{S.noCvs}</span><button className="btn btn-primary" onClick={() => fileRef.current?.click()}>{S.chooseFiles}</button></>
              ) : (
                <><span>{S.noMatch}</span><button className="btn btn-primary" onClick={() => { setBands([]); setQ(''); setBench(false); }}>{S.clearFilters}</button></>
              )}
            </div>
          )}
        </div>
        {data && rows.length > 50 && <div className="muted" style={{ marginTop: 8 }}>Showing 50 of <span className="num">{rows.length}</span>. Filter to narrow.</div>}
      </div>

      {open && <EvidencePane cvId={open} jobId={id} shortlisted={sel.has(open)} onShortlist={(on) => setSel((cur) => { const n = new Set(cur); if (on) n.add(open); else n.delete(open); return n; })} onClose={() => setOpen(null)} onChanged={load} />}
      {runId && <UploadDrawer runId={runId} onClose={() => setRunId(null)} onDone={load} />}

      {costGate && (
        <Modal title={S.costTitle} blocking
          footer={<><button className="btn btn-secondary" onClick={() => setCostGate(null)}>{S.cancel}</button><button className="btn btn-primary" onClick={() => void startRun(costGate.files)}>{S.confirmSpend}</button></>}>
          <p>{S.costBody(costGate.fresh)}</p>
          <table className="grid" style={{ width: '100%' }}>
            <tbody>
              <tr style={{ cursor: 'default' }}><td>{S.costFresh}</td><td className="r num">{costGate.fresh}</td></tr>
              <tr style={{ cursor: 'default' }}><td>{S.costCached}</td><td className="r num">{Math.max(0, costGate.total - costGate.fresh)}</td></tr>
              <tr style={{ cursor: 'default' }}><td>{S.costProjected}</td><td className="r num"><strong>{usd(costGate.est.est_cost_usd)}</strong>{costGate.est.ceiling_usd != null && <span className="muted"> · ceiling {usd(costGate.est.ceiling_usd)}</span>}</td></tr>
              <tr style={{ cursor: 'default' }}><td>{S.costQuota}</td><td className="r num">{usd(quota)}</td></tr>
            </tbody>
          </table>
        </Modal>
      )}
      {shortlisting && <ShortlistModal jobId={id} rows={(data?.rows ?? []).filter((r) => sel.has(r.cv_id))} onClose={() => { setShortlisting(false); setPicked(new Set()); }} />}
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
      <td className="reason" title={r.reason}>{manual ? 'No readable text. Needs OCR or a person to read the file.' : stripReason(r.reason)}</td>
      <td><MustStrip verdicts={r.must_haves} /></td>
      <td><button className="btn btn-ghost btn-sm" onClick={onOpen}>Open</button></td>
    </tr>
  );
}
