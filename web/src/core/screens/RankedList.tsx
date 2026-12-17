import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from 'react';
import { poll } from '../poll';
import { useLocation, useParams, useSearchParams } from 'react-router-dom';
import { api, fire } from '../api';
import { listApi } from '../api.list';
import type { Band, JobSummary, Run, SecondPassEstimate, Weights } from '../types';
import type { AddStart, ListJob, ListRanked, ListRow } from '../types.list';
import { useApp } from '../state';
import { BandChip, Button, Card, EmptyState, ErrorState, FilterChip, Flag, Icon, PageHead, Skeleton, Tag } from '../components/ui';
import { useRailCollapse } from '../components/Shell';
import { guideDone } from '../components/Guide';
import { fmtTime, isKw, isOutageKw, shortModel } from '../util';
import { BANDS, bandCounts, bandOf, codilityFail, hasFinding, isBench, isFlagged, lockBlocks, lockLabel, noText, preTick, rowFlag, rowTags, useWindow, type RowFlag, type RowTag } from '../util.list';
import { BAND_TEXT, S } from '../strings';
import { LIST_DS } from '../strings/list';
import { FlaggedPanel } from './FlaggedPanel';
import { KeywordConfirm } from './KeywordConfirm';
import { UploadDrawer } from './UploadDrawer';
import { EvidencePane } from './EvidencePane';
import { ShortlistModal } from './ShortlistModal';
import { SECOND_ROLES, SecondCheckConfirm } from './SecondCheck';
import { SecondChip } from './listSecond';
import '../styles/list.css';

const DEFAULT_W: Weights = { must_haves: 50, years: 20, skills: 20, nice: 10 };
const SECOND_MAX = 20;
const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ');
type View = 'all' | 'flagged' | 'bench';

/** Job page (contract C4): who do I send? Title, one facts line, one primary, the filter row, one line per person. */
export function RankedList() {
  const { id = '' } = useParams();
  const [sp] = useSearchParams();
  const routeKey = useLocation().key;
  const { cfg, aiOff, term, toast, setKw, session } = useApp();
  const collapseRail = useRailCollapse();
  const bench = cfg.ui.benchStaffing === true; // config flag: people are engineers on a bench, not candidates
  const finops = cfg.ui.showRecruiterFinOpsPopups;
  const viewOnly = session.role === 'viewer';

  const [job, setJob] = useState<ListJob | null>(null);
  const [summary, setSummary] = useState<JobSummary | null>(null);
  const [data, setData] = useState<ListRanked | null>(null);
  const [err, setErr] = useState(false);
  const [bands, setBands] = useState<Band[]>([]);
  const [view, setView] = useState<View>('all');
  const [q, setQ] = useState('');
  const [w, setW] = useState<Weights>(DEFAULT_W);
  const [touched, setTouched] = useState(false);
  const [wOpen, setWOpen] = useState(false);
  const [picked, setPicked] = useState<Set<string> | null>(null); // null = untouched: Band A is ticked
  const [rationales, setRationales] = useState<Record<string, string>>({});
  const [askWhy, setAskWhy] = useState<string | null>(null);
  const baseline = useRef<Record<string, Band>>({});
  const [open, setOpen] = useState<string | null>(null);
  const [add, setAdd] = useState<AddStart | null>(null);
  const [drag, setDrag] = useState(false);
  const [shortlisting, setShortlisting] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [confirmAsk, setConfirmAsk] = useState(false);
  const [secondAsk, setSecondAsk] = useState<{ rows: ListRow[]; est: SecondPassEstimate } | null>(null);
  const [secondBusy, setSecondBusy] = useState(false);
  const [pool, setPool] = useState<{ runId: string; done: number; n: number } | null>(null);
  const [poolErr, setPoolErr] = useState(false);
  const [total, setTotal] = useState<number | null>(null);
  const [wasBands, setWasBands] = useState<Record<string, string>>(() => { try { return JSON.parse(localStorage.getItem('ats_was_bands') ?? '{}'); } catch { return {}; } });
  const before = useRef<Record<string, string>>({});
  const seq = useRef(0);
  const touchedRef = useRef(false); // local slider state wins once the user has moved one
  const viewed = useRef('');
  const flagsDone = useRef('');
  const loadedFor = useRef<string | null>(null);
  const actionsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setQ(''); setRationales({}); setAskWhy(null); baseline.current = {};
    setJob(null); setData(null); setPicked(null); setOpen(null); setView('all'); setBands([]); setTotal(null); touchedRef.current = false; setTouched(false);
    listApi.job(id).then(setJob).catch(() => undefined);
    api.jobs().then((j) => setSummary(j.find((x) => x.id === id) ?? null)).catch(() => undefined);
  }, [id]);

  const load = useCallback(() => {
    const mine = ++seq.current;
    setErr(false);
    const query = { include_bench: true, ...(touched ? { w_must: w.must_haves, w_years: w.years, w_skills: w.skills, w_nice: w.nice } : {}) };
    api.ranked(id, query).then((r) => {
      if (mine !== seq.current) return;
      loadedFor.current = id;
      if (!touched) for (const row of r.rows) baseline.current[row.cv_id] = row.overridden_band ?? row.band;
      setData(r as ListRanked);
      setTotal(r.rows.length);
      if (!touchedRef.current) setW((cur) => (JSON.stringify(cur) === JSON.stringify(r.weights) ? cur : r.weights)); // same object -> no reload loop
      if (viewed.current !== id) {
        viewed.current = id;
        fire('band.viewed', { job_id: id, rows: r.rows.length });
        if (!session.pilot) guideDone('open');
      }
    }).catch(() => mine === seq.current && setErr(true));
  }, [id, w, touched, session.pilot]);
  useEffect(() => { const t = setTimeout(load, touched ? 200 : 0); return () => clearTimeout(t); }, [load, touched]);
  useEffect(() => { collapseRail(!!open); return () => collapseRail(false); }, [open, collapseRail]);

  const all = useMemo(() => data?.rows ?? [], [data]);
  const counts = useMemo(() => bandCounts(all), [all]);
  const flaggedN = all.filter(isFlagged).length;
  const hasSecond = all.some((r) => r.second_pass?.status === 'done' || r.second_pass?.status === 'pending');
  const benchN = data?.bench_count ?? all.filter(isBench).length;
  const kwCount = all.filter(isKw).length;
  const outageKw = all.filter(isOutageKw).length; // a low-confidence keyword row on a healthy day is no outage: no "AI scoring is back" banner
  const rows = useMemo(() => {
    // Search changes visibility only. The send dialog always receives the full selection.
    const term = q.trim().toLowerCase();
    let r = term ? all.filter((row) => [row.display_name, row.reason].some((value) => value?.toLowerCase().includes(term))) : all;
    if (view === 'flagged') r = r.filter(hasFinding);
    if (view === 'bench') r = r.filter(isBench);
    return bands.length ? r.filter((x) => bands.includes(noText(x) ? 'D' : bandOf(x))) : r;
  }, [all, bands, view, q]);

  // A local weight preview cannot promote someone past the saved shortlist check.
  const lower = useMemo(() => new Set(all.filter((r) =>
    [bandOf(r), r.overridden_band ?? baseline.current[r.cv_id]].some((b) => b === 'C' || b === 'D')
  ).map((r) => r.cv_id)), [all]);
  const sel = useMemo(() => {
    const ids = new Set(all.filter((r) => picked ? picked.has(r.cv_id) && !lockBlocks(r) : preTick(r)).map((r) => r.cv_id));
    for (const cv of lower) if (!rationales[cv]) ids.delete(cv);
    return ids;
  }, [picked, all, lower, rationales]);
  const tick = useCallback((cv: string, on: boolean, rationale?: string) => {
    if (on && all.some((r) => r.cv_id === cv && lockBlocks(r))) return; // another pod holds them (contract S2)
    if (on && lower.has(cv) && !rationale) { setAskWhy(cv); setOpen(cv); return; }
    setRationales((prev) => {
      const next = { ...prev };
      if (on && rationale) next[cv] = rationale; else delete next[cv];
      return next;
    });
    setPicked((cur) => {
      const n = new Set(cur ?? all.filter(preTick).map((r) => r.cv_id));
      if (on) n.add(cv); else n.delete(cv);
      return n;
    });
  }, [all, lower]);
  const sendRows = all.filter((r) => sel.has(r.cv_id));
  const keywordPicked = sendRows.filter(isKw);
  const codilityRow = sendRows.find(codilityFail);
  const send = useCallback(() => { if (keywordPicked.length && !confirmed) setConfirmAsk(true); else setShortlisting(true); }, [keywordPicked.length, confirmed]);

  // Each visit may open a particular person's evidence, even from a dialog on the same job.
  useEffect(() => {
    if (!data || loadedFor.current !== id || flagsDone.current === routeKey) return;
    const cv = sp.get('cv');
    const target = cv === 'top' ? data.rows[0] : cv ? data.rows.find((r) => String(r.cv_id) === cv) : undefined;
    if (cv && q) setQ('');
    flagsDone.current = routeKey;
    if (sp.get('flagged') === '1') { const f = data.rows.find(isFlagged); if (f) { setView('flagged'); setOpen(f.cv_id); } }
    else if (target) setOpen(target.cv_id);
    if (sp.get('send') === '1' && data.rows.some(preTick)) setShortlisting(true);
  }, [data, id, routeKey, sp, q]);

  // Rank the pool (new job with no ranked CVs): start, then poll the run into the facts line.
  const watch = useCallback((runId: string, n: number) => { setPoolErr(false); setPool({ runId, done: 0, n }); }, []);
  const rank = useCallback(async () => {
    setPoolErr(false);
    try { const r = await listApi.scorePool(id); if (r.run_id == null) load(); else watch(String(r.run_id), r.n); }
    catch { setPoolErr(true); }
  }, [id, load, watch]);
  useEffect(() => { const r = sp.get('run'); if (r) watch(r, 0); }, [sp, watch]);
  const poolRun = pool?.runId;
  useEffect(() => {
    if (!poolRun) return;
    let live = true;
    const stop = poll(() => api.run(poolRun).then((r) => {
      if (!live) return;
      setPool({ runId: poolRun, done: r.done, n: r.total });
      if (r.status === 'done' || r.status === 'partial') { stop(); setPool(null); afterRun.current(); }
      else if (r.done > 0) load();
    }).catch(() => { if (live) { stop(); setPool(null); setPoolErr(true); } }), 1500);
    return () => { live = false; stop(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [poolRun]);

  // Second AI check on the ticked rows.
  const secondOn = cfg.second_pass?.enabled !== false;
  const secondMax = cfg.second_pass?.max_cvs ?? SECOND_MAX;
  const secondRole = SECOND_ROLES.includes(session.role);
  const anyPending = all.some((r) => r.second_pass?.status === 'pending');
  useEffect(() => { if (!anyPending) return; const t = setTimeout(load, 1000); return () => clearTimeout(t); }, [anyPending, data, load]);
  const secondDisabled = !sendRows.length || sendRows.length > secondMax;
  const askSecond = async () => {
    if (!secondOn || !secondRole || secondDisabled || secondBusy) return;
    setSecondBusy(true);
    try { setSecondAsk({ rows: sendRows, est: await api.secondPass(id, sendRows.map((row) => row.cv_id), true) }); }
    catch { toast(S.secStartErr, 'err'); }
    finally { setSecondBusy(false); }
  };
  const runSecond = async (ids: string[]) => {
    if (!secondOn || !secondRole || !ids.length || secondBusy) return;
    setSecondBusy(true);
    try {
      const run = await api.secondPass(id, ids);
      setSecondAsk(null);
      if (run.n > 0) toast(S.secStarted);
      load();
    }
    catch { toast(S.secStartErr, 'err'); }
    finally { setSecondBusy(false); }
  };

  // AI back after a pause: the shell banner asks this screen to re-score the keyword rows.
  const afterRun = useRef<() => void>(() => undefined);
  afterRun.current = () => {
    const prev = before.current;
    if (!Object.keys(prev).length) { load(); return; }
    before.current = {};
    api.ranked(id, { include_bench: true }).then((r) => {
      const changed = r.rows.filter((x) => prev[x.cv_id] && !isKw(x) && prev[x.cv_id] !== (x.overridden_band ?? x.band));
      const wb = { ...wasBands, ...Object.fromEntries(changed.map((x) => [x.cv_id, prev[x.cv_id]])) };
      setWasBands(wb); localStorage.setItem('ats_was_bands', JSON.stringify(wb));
      toast(S.degRescored(Object.keys(prev).length));
      setData(r as ListRanked);
    }).catch(load);
  };
  const rescore = useCallback(async () => {
    try {
      before.current = Object.fromEntries(all.filter(isKw).map((r) => [r.cv_id, bandOf(r)]));
      const r = await api.rescoreAi(id);
      watch(String(r.run_id), r.n);
    } catch { toast(S.rankErr, 'err'); }
  }, [id, all, toast, watch]);
  const rescoreRef = useRef(rescore);
  rescoreRef.current = rescore;
  useEffect(() => { setKw(data ? { jobId: id, count: outageKw, rescore: () => rescoreRef.current() } : null); }, [data, outageKw, id, setKw]);
  useEffect(() => () => setKw(null), [setKw]);

  // Weights popover closes on a click outside or Escape.
  useEffect(() => {
    if (!wOpen) return;
    const away = (e: MouseEvent) => { if (!actionsRef.current?.contains(e.target as Node)) setWOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setWOpen(false); };
    document.addEventListener('mousedown', away); document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc); };
  }, [wOpen]);
  const setWeight = (k: keyof Weights, v: number) => { touchedRef.current = true; seq.current++; setTouched(true); setW({ ...w, [k]: v }); };
  const resetWeights = () => { touchedRef.current = false; seq.current++; setTouched(false); setW(DEFAULT_W); };

  // Files dropped anywhere on the job page open the drawer already running (K6).
  const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes('Files');
  const canDrop = !viewOnly && !add;
  const onDragOver = (e: DragEvent) => { if (canDrop && hasFiles(e)) { e.preventDefault(); if (!drag) setDrag(true); } };
  const onDragLeave = (e: DragEvent) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrag(false); };
  const onDrop = (e: DragEvent) => {
    if (!canDrop || !hasFiles(e)) return;
    e.preventDefault(); setDrag(false);
    const files = Array.from(e.dataTransfer.files);
    if (files.length) setAdd({ kind: 'files', files });
  };

  const rowH = cfg.ui.density === 'comfortable' ? 44 : 38;
  const win = useWindow(rows.length, rowH);
  const title = job?.title ?? summary?.title ?? '';
  const unit = job?.unit ?? summary?.unit ?? '';
  const nCvs = total ?? summary?.cv_count ?? null;
  const empty = !!data && !err && all.length === 0 && !q;
  const noMatch = !!data && !err && rows.length === 0 && !empty;
  const clearFilters = () => { setBands([]); setQ(''); setView('all'); };
  const toggleBand = (b: Band) => setBands((cur) => (cur.includes(b) ? cur.filter((x) => x !== b) : [...cur, b]));

  const WL: [keyof Weights, string][] = [['must_haves', S.wMust], ['years', S.wYears], ['skills', S.wSkills], ['nice', S.wNice]];

  const meta = (
    <span className="jl-meta">
      {unit && <span data-quote>{unit}</span>}
      {nCvs != null && <span>{S.cvCount(nCvs)}</span>}
      {job?.source_ref && cfg.job_source?.name && <span data-testid="source-fact">{S.sourceFact(cfg.job_source.name, job.source_ref)}</span>}
      {pool && <span className="jl-meta-run" role="status" data-testid="rank-progress"><i className="spin" />{pool.n > 0 && S.rankedProgress(pool.done, pool.n)}</span>}
    </span>
  );

  return (
    <div className="page page-wide page-fill jl" onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop}>
      <PageHead title={title} meta={meta} crumb={[{ label: term('job_plural', S.navJobs), to: '/' }]}
        secondary={
          <div className="jl-actions" ref={actionsRef}>
            <Button icon="upload" disabled={viewOnly} onClick={() => setAdd({ kind: 'upload' })}>{S.addCvs}</Button>
            {wOpen && (
              <div className="jl-pop" role="dialog" aria-label={S.weights} data-testid="weights">
                <div className="jl-pop-head"><span>{S.weights}</span><Button size="sm" icon="refresh" disabled={!touched} onClick={resetWeights}>{S.resetWeights}</Button></div>
                {WL.map(([k, label]) => (
                  <label key={k} className="jl-w"><span>{label}</span>
                    <input type="range" min={0} max={100} step={5} value={w[k]} onChange={(e) => setWeight(k, Number(e.target.value))} aria-label={label} />
                    <span className="num">{w[k]}</span>
                  </label>
                ))}
                {finops && touched && data?.cached && <span className="jl-pill ok mono num" data-ds="finops">{LIST_DS.cachedExtraction}</span>}
              </div>
            )}
          </div>
        }
        primary={<>
          {viewOnly && <Tag icon="eye">{S.viewOnly}</Tag>}
          {secondOn && secondRole && <Button icon="shield" data-testid="second-run" busy={secondBusy} disabled={secondDisabled} title={sel.size > secondMax ? S.secMax(secondMax) : undefined} onClick={() => void askSecond()}>{S.sendCount(S.secTitle, sel.size)}</Button>}
          <Button variant="primary" data-primary icon="send" disabled={!sel.size || viewOnly} title={viewOnly ? S.viewOnly : undefined} onClick={send}>{S.sendCount(term('send_shortlist', S.send), sel.size)}</Button>
        </>} />

      <div className={cx('split', open && 'jl-split-open')}>
        <div className="split-list">
          <div className={cx('toolbar', aiOff && 'jl-muted')} data-testid="filters" role="group" aria-label={S.bandLabel}>
            <span className="jl-band-label">{S.bandLabel}</span>
            {BANDS.map((b) => <FilterChip key={b} active={bands.includes(b)} count={counts[b]} title={`Band ${b} · ${BAND_TEXT[b]}`} onClick={() => toggleBand(b)}>{b}</FilterChip>)}
            {(flaggedN > 0 || view === 'flagged') && <FilterChip active={view === 'flagged'} count={flaggedN} title={S.tipFlagged} onClick={() => setView(view === 'flagged' ? 'all' : 'flagged')}>{S.flaggedTab}</FilterChip>}
            {benchN > 0 && <FilterChip active={view === 'bench'} title={S.tipBenchTab} onClick={() => setView(view === 'bench' ? 'all' : 'bench')}><span data-ds="bench-filter">{LIST_DS.benchFilter(benchN)}</span></FilterChip>}
            <label className="search"><Icon name="search" /><input className="input" placeholder={S.searchPh} aria-label={S.searchPh} value={q} onChange={(e) => setQ(e.target.value)} /></label>
            <span className="grow" />
          </div>

          {codilityRow && (
            <div className="jl-inline" role="status" data-testid="codility-caution">
              <Icon name="flag" size={14} /><span data-quote>{codilityRow.alias ?? codilityRow.display_name}</span>
              <span className="num" data-ds="codility">{LIST_DS.codilityFail(codilityRow.codility?.score ?? 41, codilityRow.codility?.days_ago ?? 4)}</span>
            </div>
          )}

          <Card flush className="jl-card">
            <div className={cx('jl-list', kwCount > 0 && 'jl-kw', hasSecond && 'jl-sec')} data-testid="list" role="table" aria-busy={!data && !err}>
              {view === 'flagged' && <FlaggedPanel n={rows.length} onBack={() => setView('all')} />}
              <div className={cx('jl-head', aiOff && 'muted-score')} role="row">
                <span className="jl-c-tick num" role="columnheader">{S.colShortlist(sel.size)}</span>
                <span className="jl-c-name" role="columnheader">{term('person', bench ? S.colEngineer : S.colCandidate)}</span>
                <span className="jl-c-score" role="columnheader" aria-sort="descending"><button type="button" className="jl-wbtn" data-testid="weights-open" title={`${S.sortedHigh} · ${S.weights}`} aria-label={S.weights} onClick={() => setWOpen(true)}>{S.colScore}<Icon name="sliders" size={12} /></button></span>
                <span role="columnheader">{S.colTags}</span>
              </div>
              <div className="jl-body" onScroll={win.onScroll}>
                {err && <ErrorState title={S.rankedErr} onRetry={load} />}
                {!data && !err && <Skeleton rows={8} />}
                {data && !err && rows.length > 0 && (
                  <div style={{ paddingTop: win.padTop, paddingBottom: win.padBottom }}>
                    {rows.slice(win.start, win.end).map((r) => (
                      <RowView key={r.cv_id} r={r} bench={bench} was={wasBands[r.cv_id]} ticked={sel.has(r.cv_id)} open={open === r.cv_id}
                        onOpen={() => setOpen(r.cv_id)} onTick={(on) => tick(r.cv_id, on)} />
                    ))}
                  </div>
                )}
                {empty && (poolErr
                  ? <ErrorState title={S.rankErr} onRetry={() => void rank()} />
                  : <EmptyState title={S.noCvs} icon="users" action={<span className="row">
                      <Button icon="upload" disabled={viewOnly} onClick={() => setAdd({ kind: 'upload' })}>{S.addCvs}</Button>
                      <Button variant="primary" data-primary icon="activity" busy={!!pool} disabled={viewOnly} onClick={() => void rank()}>{S.rankPool}</Button>
                    </span>} />)}
                {noMatch && <EmptyState title={S.noMatch} icon="search" action={<Button icon="x" onClick={clearFilters}>{S.clearFilters}</Button>} />}
              </div>
            </div>
          </Card>
        </div>

        {open && <EvidencePane key={open} cvId={open} jobId={id} shortlisted={sel.has(open)} lowerBand={lower.has(open)} askWhy={askWhy === open} onShortlist={(on, why) => tick(open, on, why)} onClose={() => { setAskWhy(null); setOpen(null); }} onChanged={load} />}
      </div>

      {drag && <div className="jl-drop" data-testid="drop-overlay"><Icon name="upload" size={20} />{S.dropOverlay}</div>}
      {add && <UploadDrawer jobId={id} start={add} demo={!session.pilot && summary?.demo_batch_size !== 0} onClose={() => setAdd(null)} onDone={(_r: Run) => load()} onLeave={watch} onShowFlagged={() => { setAdd(null); setBands([]); setView('flagged'); }} />}
      {secondAsk && <SecondCheckConfirm people={secondAsk.rows} est={secondAsk.est} model={shortModel(cfg.second_pass?.model ?? 'sonnet')} busy={secondBusy} onCancel={() => setSecondAsk(null)} onRun={(ids) => void runSecond(ids)} />}
      {confirmAsk && <KeywordConfirm k={keywordPicked.length} n={sel.size} onWait={() => setConfirmAsk(false)} onSend={() => { setConfirmAsk(false); setConfirmed(true); setShortlisting(true); }} />}
      {shortlisting && (
        <ShortlistModal jobId={id} rationales={rationales} confirmed={confirmed} jobTitle={title} rows={sendRows}
          onClose={(sent) => { setShortlisting(false); setConfirmed(false); if (sent) { setPicked(new Set()); setRationales({}); } }}
          {...({ onUntick: (cvId: string) => tick(cvId, false) } as object) /* seam with the send modal: removing a name chip unticks the row */} />
      )}
    </div>
  );
}

const day = (iso?: string) => (iso ? fmtTime(iso).text.split(',')[0] : '');
const TAG_TEXT = (t: RowTag, r: ListRow): string => ({
  years: S.yrs(t.n ?? 0), missing: S.missing(t.n ?? 0), agency: S.tagAgency, internal: S.tagInternal, bench: S.tagBench, locked: lockLabel(r.lock), codility: S.tagCodility,
})[t.kind];
/** What the tag means, in the recruiter's words (six words at most). */
const TAG_TIP = (t: RowTag, r: ListRow): string => ({
  years: S.tipYears, missing: S.tipMissing, agency: r.owned_until ? S.tipAgencyUntil(day(r.owned_until)) : S.tipAgency, internal: S.tipInternal,
  bench: r.bench_rolloff_date ? S.tipBenchFrom(day(r.bench_rolloff_date)) : S.tipBench, locked: r.lock?.message || S.tipLocked, codility: S.tipCodility,
})[t.kind];
const FLAG_TEXT = (f: RowFlag): string => ({
  manipulation: S.flagManip, scores_differ: S.scoresDiffer, partial: S.partlyRead, duplicate: S.flagDuplicate, band_changed: S.flagBandChanged, approved: S.ansApproved, hold: S.ansHold,
  declined: S.ansDeclined, interview: S.ansInterview, pass: S.ansPass, sent: S.ansSent,
})[f.kind];
const FLAG_TIP = (f: RowFlag): string => ({
  manipulation: S.tipManip, scores_differ: S.tipScoresDiffer, partial: `${LIST_DS.partial} · ${S.tipPartial}`, duplicate: S.tipDuplicate, band_changed: S.tipBandChanged, approved: S.tipApproved, hold: S.tipHold,
  declined: S.tipDeclined, interview: S.tipInterview, pass: S.tipPass, sent: S.tipSent,
})[f.kind];

/** One score chip per row: the percent in the band colour; `Keyword Match (BM25)` when rules scored it; `No text`, never 0%. */
function ScoreChip({ r }: { r: ListRow }) {
  const band = bandOf(r);
  if (noText(r)) return <span className="score score-d" data-testid="band-chip" data-band="D" title={S.tipNoText} aria-label={`Band D · ${BAND_TEXT.D}`}>{S.noText}</span>;
  if (isKw(r)) return <span className="score score-kw" data-testid="band-chip" data-band={band} data-ds="keyword" title={`${LIST_DS.keywordChip} · ${S.tipKeyword}`} aria-label={`Band ${band} · ${BAND_TEXT[band]} · ${Math.round(r.score)}`}>{S.kwPlain}</span>;
  // a must-have not met caps the band below what the score alone would give: the title says why (the list order is unchanged)
  const capped = band !== 'A' && r.must_haves.some((v) => v !== 'met');
  return <BandChip band={band} score={r.score} why={capped ? S.cappedWhy(r.reason || S.cappedMust) : undefined} />;
}

/** Parse state of the CV in a fixed last column (DS 6.3: a state on every row). Quiet when the CV was read in full, marked when it was not. */
function IngestGlyph({ r }: { r: ListRow }) {
  const st = r.ingest_facts?.status ?? r.ingest ?? 'complete';
  const f = r.ingest_facts;
  const bad = st === 'failed' || st === 'needs_ocr';
  const label = st === 'complete' && f ? LIST_DS.ingestPages(f.pages_parsed, f.pages_total, f.chars) : st === 'partial' && f ? `${LIST_DS.partial}: ${f.pages_parsed}/${f.pages_total} pages` : LIST_DS.ingest[st] ?? LIST_DS.ingest.complete;
  const tip = bad ? S.tipIngestFail : st === 'partial' ? S.tipPartial : S.tipIngestOk;
  return <span className={cx('jl-ingest', st === 'partial' && 'warn', bad && 'lock')} role="img" aria-label={label} title={tip} data-ingest={st}><Icon name="file" size={14} /></span>;
}

/** Every row has the same five columns: tick, name, score, tags (the flag is its last chip), parse state. */
function RowView({ r, bench, was, ticked, open, onOpen, onTick }: { r: ListRow; bench: boolean; was?: string; ticked: boolean; open: boolean; onOpen: () => void; onTick: (on: boolean) => void }) {
  const tags = rowTags(r, bench);
  const flag = rowFlag(r, was);
  return (
    <div className={cx('list-row jl-row', ticked && 'ticked', open && 'sel')} data-testid="row" role="button" tabIndex={0} aria-pressed={open} onClick={onOpen}
      onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onOpen(); } }}>
      <span className="jl-c-tick" onClick={(e) => e.stopPropagation()}>
        <input type="checkbox" className="check" checked={ticked} disabled={lockBlocks(r) && !ticked} title={lockBlocks(r) ? r.lock?.message : undefined} onChange={(e) => onTick(e.target.checked)} aria-label={S.tickAria(r.alias ?? r.display_name)} />
      </span>
      <strong className="row-title jl-c-name" data-quote>{r.alias ?? r.display_name}</strong>
      <span className="jl-c-score"><ScoreChip r={r} /><SecondChip sp={r.second_pass} /></span>
      <span className="jl-c-tags">
        <span className="row-tags">{tags.map((t) => <Tag key={t.kind} title={TAG_TIP(t, r)}>{TAG_TEXT(t, r)}</Tag>)}</span>
        {flag && <Flag tone={flag.tone} title={flag.title && (flag.kind === 'band_changed' || flag.kind === 'scores_differ') ? `${FLAG_TIP(flag)} · ${flag.title}` : FLAG_TIP(flag)}>{FLAG_TEXT(flag)}</Flag>}
      </span>
      <IngestGlyph r={r} />
    </div>
  );
}
