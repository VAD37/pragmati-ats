import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { api, fire } from '../api';
import type { Band, Job, JobSummary, Ranked, Row, Run, Weights, Estimate, UploadSource, SecondPassEstimate } from '../types';
import { useApp } from '../state';
import { BandBadge, ErrorState, Modal, MustStrip, RowFlags } from '../components/ui';
import { useCrumbTitle, useRailCollapse } from '../components/Shell';
import { isKw, money, plural, shortModel, stripReason, usd } from '../util';
import { DEG, INTEG, S, SECOND } from '../strings';
import { FlaggedPanel } from './FlaggedPanel';
import { KeywordConfirm } from './KeywordConfirm';
import { UploadDrawer } from './UploadDrawer';
import { EvidencePane } from './EvidencePane';
import { ShortlistModal } from './ShortlistModal';
import { SECOND_ROLES, SecondCheckConfirm, SecondPassChip } from './SecondCheck';

const BANDS: Band[] = ['A', 'B', 'C', 'D'];
const WLABEL: Record<keyof Weights, string> = { must_haves: 'Must-haves', years: 'Years', skills: 'Skills', nice: 'Nice-to-haves' };
/** Band A rows that can go out without a second look (screens.md section 1). */
const BLOCKING = ['assessment_failed', 'pod_lock', 'needs_ocr', 'duplicate'];
const preTick = (r: Row) => !isKw(r) && (r.overridden_band ?? r.band) === 'A' && !r.flags.some((f) => BLOCKING.includes(f));
const DEFAULT_W: Weights = { must_haves: 50, years: 20, skills: 20, nice: 10 };

const isFlagged = (r: Row) => r.integrity?.status === 'flagged';
const PULL_ROLES = ['recruiter', 'fde', 'admin'];
const SECOND_MAX = 20;

export function RankedList() {
  const { id = '' } = useParams();
  const [sp] = useSearchParams();
  const changedOnly = sp.get('changed') === '1';
  const { cfg, aiOff, term, metrics, toast, canInspect, degraded, setKw, session } = useApp();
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
  const [source, setSource] = useState<UploadSource>('external_direct');
  const [agency, setAgency] = useState('');
  const [costGate, setCostGate] = useState<{ est: Estimate; files: File[] | null; fresh: number; total: number } | null>(null);
  const [shortlisting, setShortlisting] = useState(false);
  const [pauseGate, setPauseGate] = useState<{ files: File[] | null } | null>(null);
  const [kwOnly, setKwOnly] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [confirmAsk, setConfirmAsk] = useState(false);
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const [flaggedFirst, setFlaggedFirst] = useState(false);
  const [panel, setPanel] = useState(false);
  const [pullResult, setPullResult] = useState<{ n: number; flagged: number } | null>(null);
  const [panelVer, setPanelVer] = useState(0);
  const [secondEst, setSecondEst] = useState<number | null>(null);
  const [secondAsk, setSecondAsk] = useState<{ ids: string[]; est: SecondPassEstimate } | null>(null);
  const [secondBusy, setSecondBusy] = useState(false);
  const pulling = useRef<number | null>(null); // received count of the intake run in flight
  const [wasBands, setWasBands] = useState<Record<string, string>>(() => { try { return JSON.parse(localStorage.getItem('ats_was_bands') ?? '{}'); } catch { return {}; } });
  const before = useRef<Record<string, string>>({});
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

  const kwCount = (data?.rows ?? []).filter(isKw).length;
  const rows = useMemo(() => {
    let r = data?.rows ?? [];
    if (kwOnly) r = r.filter(isKw);
    if (flaggedOnly) r = r.filter(isFlagged);
    else if (flaggedFirst) r = [...r].sort((a, b) => Number(isFlagged(b)) - Number(isFlagged(a)));
    if (changedOnly && Object.keys(wasBands).length) r = r.filter((x) => wasBands[x.cv_id]);
    return bands.length > 1 ? r.filter((x) => bands.includes(x.band)) : r;
  }, [data, bands, kwOnly, flaggedOnly, flaggedFirst, changedOnly, wasBands]);

  useEffect(() => { const t = job?.title ?? summary?.title ?? null; setCrumb(t); return () => setCrumb(null); }, [job, summary, setCrumb]);
  const sel = useMemo(() => picked ?? new Set((data?.rows ?? []).filter(preTick).map((r) => r.cv_id)), [picked, data]);
  const setSel = (f: (s: Set<string>) => Set<string>) => setPicked(f(sel));
  const bandA = (data?.rows ?? []).filter(preTick).length;
  const keywordPicked = (data?.rows ?? []).filter((r) => sel.has(r.cv_id) && isKw(r));
  const flaggedCount = (data?.rows ?? []).filter(isFlagged).length;
  const benchN = (data?.rows ?? []).filter((r) => r.flags.includes('bench')).length;

  const secondOn = cfg.second_pass?.enabled !== false;
  const secondMax = cfg.second_pass?.max_cvs ?? SECOND_MAX;
  const secondRole = SECOND_ROLES.includes(session.role);
  const selKey = [...sel].sort().join(',');
  useEffect(() => {
    setSecondEst(null);
    if (!secondOn || !secondRole || !sel.size || sel.size > secondMax) return;
    const ids = [...sel]; let live = true;
    const t = setTimeout(() => { api.secondPass(id, ids, true).then((e) => live && setSecondEst(e.estimate_usd)).catch(() => undefined); }, 250);
    return () => { live = false; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selKey, id, secondOn, secondRole, secondMax]);
  const anyPending = (data?.rows ?? []).some((r) => r.second_pass?.status === 'pending');
  useEffect(() => { if (!anyPending) return; const t = setTimeout(load, 1000); return () => clearTimeout(t); }, [anyPending, data, load]);
  const askSecond = async () => {
    const ids = [...sel];
    try { setSecondAsk({ ids, est: await api.secondPass(id, ids, true) }); } catch { toast(SECOND.estimateErr, 'err'); }
  };
  const runSecond = async () => {
    if (!secondAsk) return;
    setSecondBusy(true);
    try { await api.secondPass(id, secondAsk.ids); setSecondAsk(null); toast(SECOND.started); load(); }
    catch { toast(SECOND.startErr, 'err'); }
    setSecondBusy(false);
  };

  const toggleBand = (b: Band) => setBands((cur) => (cur.includes(b) ? cur.filter((x) => x !== b) : [...cur, b]));
  const setWeight = (k: keyof Weights, v: number) => { touchedRef.current = true; seq.current++; setTouched(true); setW({ ...w, [k]: v }); };

  const startRun = async (files: File[] | null) => {
    try {
      const { run_id } = files ? await api.upload(id, files, source === 'external_direct' ? undefined : { source_type: source, agency: agency.trim() }) : await api.demoBatch(id);
      setCostGate(null); setRunId(run_id);
    } catch { toast(S.uploadErr, 'err'); }
  };
  const begin = async (files: File[] | null) => {
    // Only a tenant whose config asks for the cold-batch modal is estimated. The demo batch is sized by the API (demo_batch: true), never by a number typed here.
    if (cfg.cost.cold_batch_modal_usd != null && degraded && degraded.cause !== 'slow_ai') { setPauseGate({ files }); return; }
    if (cfg.cost.cold_batch_modal_usd != null && !degraded) {
      try {
        const est = await api.estimate(id, files?.length ?? 0, !files);
        const total = est.n_files ?? files?.length ?? 0;
        if (est.modal) { setCostGate({ est, files, fresh: est.cold_files ?? total, total }); fire('guardrail.shown', { kind: 'cost_modal', job_id: id }); return; }
      } catch { /* estimate unavailable: do not block the upload */ }
    }
    await startRun(files);
  };
  const onFiles = (fl: FileList | null) => { if (!fl || !fl.length) return; if (source === 'external_agency' && !agency.trim()) { toast(S.agencyName, 'err'); return; } void begin(Array.from(fl)); };

  const rescore = useCallback(async () => {
    try {
      before.current = Object.fromEntries((data?.rows ?? []).filter(isKw).map((r) => [r.cv_id, r.overridden_band ?? r.band]));
      const r = await api.rescoreAi(id);
      setRunId(r.run_id);
    } catch { toast('Re-score did not start. Nothing was lost. Retry', 'err'); }
  }, [id, data, toast]);
  const rescoreRef = useRef(rescore);
  rescoreRef.current = rescore;
  useEffect(() => { setKw(data ? { jobId: id, count: kwCount, rescore: () => rescoreRef.current() } : null); }, [data, kwCount, id, setKw]);
  useEffect(() => () => setKw(null), [setKw]);
  const pull = async () => {
    try { const r = await api.pullIntake(id); pulling.current = r.received; setPullResult(null); setRunId(r.run_id); }
    catch { toast(INTEG.pullErr, 'err'); }
  };
  const afterRun = (run?: Run) => {
    if (pulling.current !== null) {
      setPullResult({ n: pulling.current, flagged: run?.flagged ?? 0 }); pulling.current = null; setPanelVer((v) => v + 1);
      load(); return;
    }
    const prev = before.current;
    if (!Object.keys(prev).length) { load(); return; }
    before.current = {};
    api.ranked(id, {}).then((r) => {
      const changed = r.rows.filter((x) => prev[x.cv_id] && !isKw(x) && prev[x.cv_id] !== (x.overridden_band ?? x.band));
      const wb = { ...wasBands, ...Object.fromEntries(changed.map((x) => [x.cv_id, prev[x.cv_id]])) };
      setWasBands(wb); localStorage.setItem('ats_was_bands', JSON.stringify(wb));
      toast(`Re-score done: ${plural(Object.keys(prev).length, 'CV')}, ${changed.length} bands changed`);
      let note: { job: string; ids: string[]; at: number } | null = null;
      try { note = JSON.parse(localStorage.getItem('ats_kw_sent') ?? 'null'); } catch { /* none */ }
      if (note && note.job === id) {
        const sentChanged = r.rows.filter((x) => note!.ids.includes(x.cv_id) && prev[x.cv_id] && prev[x.cv_id] !== (x.overridden_band ?? x.band)).length;
        const msg = `${note.ids.length} people on the ${job?.title ?? 'job'} link were keyword-scored. AI changed ${sentChanged} bands. Review`;
        localStorage.setItem('ats_kw_notice', msg);
        toast(msg);
      }
      setData(r);
    }).catch(load);
  };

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
            {metrics?.time_to_shortlist_s != null && <div className="muted num">Upload → shared shortlist: {Math.round(metrics.time_to_shortlist_s)} s (target ≤ 15 min per batch)</div>}
            {kwCount > 0 && <div className="muted num" role="status">{DEG.listCount(kwCount, data?.rows.length ?? 0)}</div>}
            {picked === null && kwCount > 0 && bandA === 0 && <div className="sec" role="status">{DEG.allKeyword}</div>}
            {picked === null && bandA > 0 && <div className="sec" role="status">{kwCount > 0 ? DEG.tickedLine(bandA, kwCount) : S.bandA(bandA)}</div>}
          </div>
          <div className="stack" style={{ alignItems: 'flex-end', gap: 2 }}>
            {cfg.intake?.enabled && (PULL_ROLES.includes(session.role)
              ? <button className="btn btn-secondary" onClick={() => void pull()} disabled={!!runId}>{INTEG.pull(cfg.intake.source_label)}</button>
              : <><button className="btn btn-secondary" disabled>{INTEG.pull(cfg.intake.source_label)}</button><span className="muted">{INTEG.viewerOnly}</span></>)}
            {secondOn && (secondRole
              ? <button className="btn btn-secondary" disabled={!sel.size || sel.size > secondMax} onClick={() => void askSecond()}>{SECOND.action(sel.size, secondEst != null ? money(secondEst) : null)}</button>
              : <><button className="btn btn-secondary" disabled>{SECOND.action(sel.size, null)}</button><span className="muted">{SECOND.viewerOnly}</span></>)}
            {secondOn && secondRole && sel.size > secondMax && <span className="muted">{SECOND.tooMany(secondMax)}</span>}
            <button className="btn btn-primary" disabled={!sel.size} onClick={() => (keywordPicked.length && !confirmed ? setConfirmAsk(true) : setShortlisting(true))}>{S.sendCount(term('send_shortlist', S.send), sel.size)}</button>
            {!sel.size && <span className="muted">{S.tickToSend}</span>}
          </div>
        </div>

        {pullResult && (
          <div className="sec row" role="status" data-testid="pull-result">
            <span>{pullResult.n === 0 ? INTEG.resultNone : INTEG.result(pullResult.n, pullResult.flagged)}</span>
            {pullResult.flagged > 0 && <button className="btn btn-ghost btn-sm" onClick={() => { setFlaggedOnly(true); setPanel(false); }}>{INTEG.showFlagged}</button>}
          </div>
        )}
        {degraded && degraded.cause !== 'slow_ai' && <div className="sec" role="note">{DEG.dropLine}</div>}
        <div className={`dropzone ${over ? 'over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(e.dataTransfer.files); }}>
          <span className="grow">{S.dropHint}</span>
          <input ref={fileRef} type="file" multiple hidden accept=".pdf,.docx,.txt,.md" onChange={(e) => { onFiles(e.target.files); e.target.value = ''; }} aria-label="Choose CV files" />
          <select className="input" aria-label={S.sourceLabel} value={source} onChange={(e) => setSource(e.target.value as UploadSource)}>
            <option value="external_direct">{S.sourceDirect}</option><option value="external_agency">{S.sourceAgency}</option><option value="internal_bench">{S.sourceBench}</option>
          </select>
          {source === 'external_agency' && <input className="input" maxLength={80} placeholder={S.agencyName} aria-label={S.agencyName} value={agency} onChange={(e) => setAgency(e.target.value)} />}
          <button className="btn btn-secondary" disabled={source === 'external_agency' && !agency.trim()} onClick={() => fileRef.current?.click()}>{S.chooseFiles}</button>
          {canInspect && summary?.demo_batch_size !== 0 && <button className="btn btn-ghost" onClick={() => void begin(null)}>{S.demoBatch}</button>}
        </div>

        <div className="toolbar" role="group" aria-label="Filters">
          {BANDS.map((b) => <button key={b} className="chip" aria-pressed={bands.includes(b)} onClick={() => toggleBand(b)}>Band {b}{summary ? <span className="num muted">{summary.band_counts[b]}</span> : null}</button>)}
          {flaggedCount > 0 && <button className="chip" aria-pressed={flaggedOnly} onClick={() => setFlaggedOnly(!flaggedOnly)}>{INTEG.flaggedChip}<span className="num muted">{flaggedCount}</span></button>}
          {flaggedCount > 0 && <button className="chip" aria-pressed={flaggedFirst} onClick={() => setFlaggedFirst(!flaggedFirst)}>{INTEG.flaggedFirst}</button>}
          {flaggedCount > 0 && <button className="chip" aria-pressed={panel} onClick={() => setPanel(!panel)}>{INTEG.panelTab}</button>}
          {kwCount > 0 && <button className="chip" aria-pressed={kwOnly} onClick={() => setKwOnly(!kwOnly)}>{DEG.chip}<span className="num muted">{kwCount}</span></button>}
          {benchLabel && <button className="chip" aria-pressed={bench} onClick={() => setBench(!bench)}>{benchLabel}{bench ? ` (${benchN})` : ''}</button>}
          <input className="input" placeholder={S.searchPh} aria-label="Search" value={q} onChange={(e) => setQ(e.target.value)} />
          <span className="grow" />
          {cached}
        </div>

        {data?.sort_by === 'fit' && <div className="muted" role="note">{touched ? 'Checklist view: sorted by your weights.' : S.checklistView}</div>}
        <div className="weights" role="group" aria-label="Score weights">
          {(Object.keys(WLABEL) as (keyof Weights)[]).map((k) => (
            <label key={k}><span className="row"><span className="grow">{WLABEL[k]}</span><span className="num">{w[k]}</span></span>
              <input type="range" min={0} max={100} step={5} value={w[k]} onChange={(e) => setWeight(k, Number(e.target.value))} aria-label={`${WLABEL[k]} weight`} /></label>
          ))}
          {touched && <button className="btn btn-ghost btn-sm" onClick={() => { touchedRef.current = false; seq.current++; setTouched(false); setW(DEFAULT_W); }}>{S.resetWeights}</button>}
        </div>

        {panel && <FlaggedPanel jobId={id} version={panelVer} onOpen={setOpen} onBack={() => setPanel(false)} />}
        <div className="table-wrap" hidden={panel}>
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
                {data && rows.slice(0, 50).map((r) => <RowView key={r.cv_id} r={r} was={wasBands[r.cv_id]} selected={sel.has(r.cv_id)} open={open === r.cv_id}
                  onOpen={() => setOpen(r.cv_id)} onCheck={(on) => setSel((s) => { const n = new Set(s); if (on) n.add(r.cv_id); else n.delete(r.cv_id); return n; })} />)}
              </tbody>
            </table>
          )}
          {data && rows.length === 0 && !err && (
            <div className="empty">
              {data.rows.length === 0 && !bands.length && !q ? (
                <><span>{S.noCvs}</span><button className="btn btn-primary" onClick={() => fileRef.current?.click()}>{S.chooseFiles}</button></>
              ) : (
                <><span>{S.noMatch}</span><button className="btn btn-primary" onClick={() => { setBands([]); setQ(''); setBench(false); setFlaggedOnly(false); }}>{S.clearFilters}</button></>
              )}
            </div>
          )}
        </div>
        {data && rows.length > 50 && <div className="muted" style={{ marginTop: 8 }}>Showing 50 of <span className="num">{rows.length}</span>. Filter to narrow.</div>}
      </div>

      {open && <EvidencePane cvId={open} jobId={id} shortlisted={sel.has(open)} onShortlist={(on) => setSel((cur) => { const n = new Set(cur); if (on) n.add(open); else n.delete(open); return n; })} onClose={() => setOpen(null)} onChanged={() => { load(); setPanelVer((v) => v + 1); }} />}
      {runId && <UploadDrawer runId={runId} onClose={() => setRunId(null)} onDone={afterRun} />}

      {secondAsk && <SecondCheckConfirm n={secondAsk.ids.length} est={secondAsk.est} model={shortModel(cfg.second_pass?.model ?? 'sonnet')} busy={secondBusy} onCancel={() => setSecondAsk(null)} onRun={() => void runSecond()} />}
      {costGate && (
        <Modal title={S.costTitle(costGate.fresh)} blocking
          footer={<><button className="btn btn-secondary" onClick={() => setCostGate(null)}>{S.cancel}</button><button className="btn btn-primary" onClick={() => void startRun(costGate.files)}>{S.confirmSpend(costGate.fresh)}</button></>}>
          <p className="num"><strong>Estimated cost {usd(costGate.est.est_cost_usd)}</strong>{costGate.est.ceiling_usd != null && <> · batch limit {usd(costGate.est.ceiling_usd)}</>}</p>
          <p className="muted">{costGate.total - costGate.fresh > 0 ? `${costGate.total - costGate.fresh} already read, no charge. ` : ''}Re-sorting afterwards costs $0.00.</p>
          {canInspect && <p className="muted num">{S.costQuota}: {usd(quota)}</p>}
        </Modal>
      )}
      {pauseGate && (
        <Modal title="AI scoring is paused" blocking
          footer={<><button className="btn btn-secondary" onClick={() => setPauseGate(null)}>{S.cancel}</button><button className="btn btn-primary" onClick={() => { const f = pauseGate.files; setPauseGate(null); void startRun(f); }}>Continue</button></>}>
          <p>{DEG.pausedBatch}</p>
        </Modal>
      )}
      {confirmAsk && <KeywordConfirm k={keywordPicked.length} n={sel.size} onWait={() => { setConfirmAsk(false); toast(DEG.waited); }} onSend={() => { setConfirmAsk(false); setConfirmed(true); setShortlisting(true); }} />}
      {shortlisting && <ShortlistModal jobId={id} confirmed={confirmed} jobTitle={job?.title ?? ''} rows={(data?.rows ?? []).filter((r) => sel.has(r.cv_id))} onClose={(sent) => { setShortlisting(false); setConfirmed(false); if (sent) setPicked(new Set()); }} />}
    </div>
  );
}

function RowView({ r, was, selected, open, onOpen, onCheck }: { r: Row; was?: string; selected: boolean; open: boolean; onOpen: () => void; onCheck: (on: boolean) => void }) {
  const manual = r.screened_by === 'needs_person' || r.flags.includes('needs_ocr');
  const band = r.overridden_band ?? r.band;
  return (
    <tr className={open ? 'sel' : ''} onClick={onOpen}>
      <td onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={selected} onChange={(e) => onCheck(e.target.checked)} aria-label={`Select ${r.display_name}`} /></td>
      <td><div className="name-cell"><strong>{r.display_name}</strong><RowFlags row={r} /></div></td>
      <td className={isKw(r) && !manual ? 'muted-col-kw' : ''}>
        <BandBadge band={band} score={r.score} manual={manual} keyword={isKw(r)} showKwScore />{was && !isKw(r) && <span className="badge" style={{ marginLeft: 4 }}>Was {was} by keywords</span>}{r.overridden_band && <span className="badge" title={`Original ${r.original_band ?? r.band}`} style={{ marginLeft: 4 }}>was {r.original_band ?? r.band}</span>}<SecondPassChip sp={r.second_pass} />
      </td>
      <td className="reason" title={r.reason}><div className="reason-clamp">{manual ? 'No readable text. Needs OCR or a person to read the file.' : stripReason(r.reason)}</div></td>
      <td><MustStrip verdicts={r.must_haves} /></td>
      <td><button className="btn btn-ghost btn-sm" onClick={onOpen}>Open</button></td>
    </tr>
  );
}
