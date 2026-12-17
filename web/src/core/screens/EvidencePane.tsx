// Evidence pane (contract C6 as amended by H, I3, J [E]): why this score, and can it be trusted.
// One AI-EvidenceCard: header band (percent + band label, trust chips, ingest), finding block, tabs, must-haves, facts. One primary in the sticky footer.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, fire } from '../api';
import type { Band, Evidence, Integrity, IntegrityReview, MustHave, ScorePart, SecondPassEstimate } from '../types';
import { useApp } from '../state';
import { BandChip, Button, Disclosure, Drawer, ErrorState, Facts, Flag, Icon, IngestBadge, Menu, Modal, MustMeter, Segmented, Skeleton, SlideOver, Tag, WhyBox, type MenuItem } from '../components/ui';
import { guideDone } from '../components/Guide';
import { useRailCollapse } from '../components/Shell';
import { fmtTime, isKw, num1, shortModel, spanLabel } from '../util';
import { yearsRe } from '../util.list';
import { DS, S, SECOND, roleLabel } from '../strings';
import { EV_DS } from '../strings/evidence';
import { IntegrityReport } from './IntegrityReport';
import { OriginalFile } from './evidence/OriginalFile';
import { SECOND_ROLES, SecondCheckConfirm, SecondCheckSection, SecondCheckStatus } from './SecondCheck';
import { SecondChip } from './listSecond';
import '../styles/evidence.css';

type Tab = 'evidence' | 'masked' | 'original';
type LockState = 'none' | 'soft' | 'hard' | 'placed';

function lockOf(ev: Evidence): LockState {
  const s = (ev.lock?.status ?? '').toUpperCase();
  if (s.includes('HARD')) return 'hard';
  if (s.includes('PLACED')) return 'placed';
  return s.includes('SOFT') || ev.flags.includes('pod_lock') ? 'soft' : 'none';
}

/** First-pass findings, then second-check findings the first pass did not raise, then the bare injection flag. Null when nothing was found. */
function findingOf(ev: Evidence): Integrity | null {
  const first = ev.integrity?.status === 'flagged' ? ev.integrity.findings : [];
  const sp = ev.second_pass;
  const second = sp?.status === 'done' && sp.integrity?.status === 'flagged' ? sp.integrity.findings : [];
  const out = [...first, ...second.filter((f) => !first.some((x) => x.kind === f.kind && x.label === f.label &&
    JSON.stringify([...x.line_refs].sort()) === JSON.stringify([...f.line_refs].sort())))
    .map((f) => ({ ...f, label: `${f.label} · ${S.secondSuffix}` }))];
  if (!out.length && ev.flags.includes('prompt_injection')) {
    const line = ev.injection_span ?? ev.masked_lines.find((l) => /ignore (all|previous)|system prompt|rank this/i.test(l.text))?.id;
    out.push({ kind: 'prompt_injection', label: S.hiddenInstruction, line_refs: line ? [line] : [], action: '' });
  }
  return out.length ? { status: 'flagged', findings: out } : null;
}

const dsDate = (iso: string) => fmtTime(`${iso}T00:00:00+07:00`).text.split(',')[0];

/** Parse state with its page and character counts (DS 5.3.2). The kit badge has no slot for the counts, so the complete and partial states are composed here. */
/** "p1.L2" -> "Page 1, line 2 of the CV" (same wording as the guest page). */
const citeTitle = (id: string): string => { const m = /^p(\d+)\.L(\d+)$/i.exec(id); return m ? S.gCiteTitle(m[1], m[2]) : S.openLine; };

function Ingest({ ev, onRaw }: { ev: Evidence; onRaw: () => void }) {
  const f = ev.ingest_facts;
  const st = f?.status ?? ev.ingest ?? (ev.score.screened_by === 'needs_person' ? 'needs_ocr' : 'complete');
  if (st === 'failed' || st === 'needs_ocr') return <IngestBadge ingest={st} onOpenRaw={onRaw} />;
  if (!f) return <IngestBadge ingest={st} />;
  return <span className={`ingest mono num ${st === 'partial' ? 'ingest-warn' : ''}`} data-ds="ingest">{st === 'partial' ? 'Partial Extraction' : 'Parsed'}: {f.pages_parsed}/{f.pages_total} pages ({f.chars.toLocaleString('en-US')} chars)</span>;
}

/** One must-have: mark, criterion on one line, the citation chip. The line opens its quote; the chip opens the masked CV at that line. */
function MustItem({ m, quote, group, onCite }: { m: MustHave; quote?: string; group?: string; onCite: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const state = m.verdict === 'met' ? 'met' : m.verdict === 'partial' ? 'part' : 'miss';
  const cite = m.line_ids[0];
  return (
    <li className={`crit crit-${state} ${open ? 'open' : ''}`} data-testid="musthave" data-group={group}>
      <div className="ev-crit">
        <button type="button" className="crit-line" aria-expanded={quote ? open : undefined} disabled={!quote} onClick={() => setOpen(!open)} title={m.text}>
          <span className="crit-mark" role="img" aria-label={state === 'met' ? S.metWord : state === 'part' ? S.partly : S.evMissing}>{state === 'met' ? <Icon name="check" size={12} /> : state === 'part' ? <svg className="ev-part-mark" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><rect x="3" y="3" width="6" height="6" rx="1" fill="currentColor" /></svg> : <Icon name="x" size={12} />}</span>
          <span className="crit-text" data-quote>{m.text}</span>
        </button>
        {cite && <button type="button" className="ev-cite mono num" title={citeTitle(cite)} onClick={() => onCite(cite)}>{spanLabel(cite)}</button>}
      </div>
      {open && quote && <div className="crit-quote" data-quote>{quote}</div>}
    </li>
  );
}

function Masked({ text }: { text: string }) {
  return <>{text.split(/(\[[A-Z_]+\])/g).map((p, i) => (/^\[[A-Z_]+\]$/.test(p) ? <span key={i} className="ev-ph">{p}</span> : <span key={i}>{p}</span>))}</>;
}

export function EvidencePane({ cvId, jobId, shortlisted, lowerBand, askWhy, onShortlist, onClose, onChanged }: { cvId: string; jobId: string; shortlisted: boolean; lowerBand?: boolean; askWhy?: boolean; onShortlist: (on: boolean, rationale?: string) => void; onClose: () => void; onChanged: () => void }) {
  const { toast, session, cfg, isFde } = useApp();
  const collapseRail = useRailCollapse();
  const [ev, setEv] = useState<Evidence | null>(null);
  const [err, setErr] = useState(false);
  const [tab, setTab] = useState<Tab>('evidence');
  const [hit, setHit] = useState<string | null>(null);
  const [rev, setRev] = useState<IntegrityReview | null>(null);
  const [busy, setBusy] = useState(false);
  const [why, setWhy] = useState('');
  const [whyOpen, setWhyOpen] = useState(false);
  const [metOpen, setMetOpen] = useState(true);
  const [bandOpen, setBandOpen] = useState(false);
  const [band, setBand] = useState<Band>('B');
  const [bandWhy, setBandWhy] = useState('');
  const [eraseOpen, setEraseOpen] = useState(false);
  const [blindOpen, setBlindOpen] = useState(false);
  const [blindText, setBlindText] = useState('');
  const [excludeWhy, setExcludeWhy] = useState<string | null>(null);
  const [secondAsk, setSecondAsk] = useState<SecondPassEstimate | null>(null);
  const [secondBusy, setSecondBusy] = useState(false);
  const secondSection = useRef<HTMLDivElement>(null);
  const lineRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const load = useCallback(() => {
    setErr(false);
    api.evidence(cvId, jobId).then((e) => {
      setEv(e); setBand(e.overridden_band ?? e.score.band);
      if (!session.pilot) guideDone('evidence');
      const had = e.integrity?.reviewed ?? e.second_pass?.integrity?.reviewed;
      setRev(had ?? null);
    }).catch(() => setErr(true));
  }, [cvId, jobId, session.pilot]);
  useEffect(() => { setEv(null); setRev(null); setHit(null); setTab('evidence'); setWhy(''); setWhyOpen(!!askWhy); setExcludeWhy(null); load(); fire('reason.opened', { cv_id: cvId }); }, [cvId, jobId, load, askWhy]);
  useEffect(() => { collapseRail(true); return () => collapseRail(false); }, [collapseRail]);

  const pendingSecond = ev?.second_pass?.status === 'pending';
  useEffect(() => {
    if (!pendingSecond) return;
    const t = setTimeout(load, 1000);
    return () => clearTimeout(t);
  }, [pendingSecond, ev, load]);

  if (err) return <SlideOver title={S.evidenceErr} onClose={onClose}><ErrorState title={S.evidenceErr} onRetry={load} /></SlideOver>;
  if (!ev) return <SlideOver title={' '} onClose={onClose}><Skeleton rows={6} /></SlideOver>;

  const current = ev.overridden_band ?? ev.score.band;
  const manual = ev.score.screened_by === 'needs_person';
  const kw = isKw({ screened_by: ev.score.screened_by });
  const lock = lockOf(ev);
  const viewer = session.role === 'viewer';
  const finding = findingOf(ev);
  const partial = (ev.ingest_facts?.status ?? ev.ingest) === 'partial';
  const sp = ev.second_pass;
  const secondEnabled = cfg.second_pass?.enabled !== false;
  const canRunSecond = secondEnabled && SECOND_ROLES.includes(session.role) && !manual && sp?.unavailable_reason !== 'no_text' &&
    (sp?.status == null || sp.status === 'none' || sp.status === 'unavailable');
  const canErase = (session.role === 'fde' || session.role === 'admin') && ev.candidate_id != null && !ev.flags.includes('erased');
  const needWhy = (lowerBand || current === 'C' || current === 'D') && !shortlisted;
  const blockCause = lock === 'hard' || lock === 'placed' || ev.lock?.blocks ? <span className="tag" data-ds="lock">{EV_DS.hardLock}</span> : viewer ? <Tag>{S.evViewOnly}</Tag> : null;

  const jump = (id: string) => {
    setTab('masked'); setHit(id); fire('span.opened', { cv_id: cvId, line_id: id });
    setTimeout(() => lineRefs.current[id]?.scrollIntoView?.({ block: 'center' }), 0);
  };
  const review = async (decision: 'confirmed' | 'cleared', note: string) => {
    // DS 5.3.3: excluding a person is a logged human decision and needs 20+ characters.
    if (decision === 'confirmed' && note.trim().length < 20) { setExcludeWhy(note); return; }
    setBusy(true);
    try { await api.reviewIntegrity(cvId, decision, note.trim(), ev.integrity?.review_scope); setExcludeWhy(null); toast(S.decisionSaved); load(); onChanged(); }
    catch (e) { toast(S.saveFailed, 'err'); if ((e as { status?: number }).status === 409) load(); }
    setBusy(false);
  };
  // Band C or D: the first press opens the justification box (DS 5.3.3); the second, with 20+ characters, adds the person.
  const add = () => {
    if (needWhy && (!whyOpen || Array.from(why.trim()).length < 20)) { setWhyOpen(true); return; }
    onShortlist(true, needWhy ? why.trim() : undefined); setWhy(''); setWhyOpen(false);
  };
  const saveBand = async () => {
    setBusy(true);
    try { await api.override(cvId, jobId, band, bandWhy.trim()); toast(S.bandSaved); setBandOpen(false); setBandWhy(''); load(); onChanged(); }
    catch { toast(S.saveFailed, 'err'); }
    setBusy(false);
  };
  const erase = async () => {
    if (ev.candidate_id == null) return;
    setBusy(true);
    try { const r = await api.eraseCandidate(ev.candidate_id); toast(S.erased(r.receipt)); setEraseOpen(false); onChanged(); onClose(); }
    catch { toast(S.eraseFailed, 'err'); }
    setBusy(false);
  };
  const askSecond = async () => {
    if (!canRunSecond || secondBusy) return;
    setSecondBusy(true);
    try { setSecondAsk(await api.secondPass(jobId, [cvId], true)); }
    catch { toast(SECOND.estimateErr, 'err'); }
    finally { setSecondBusy(false); }
  };
  const runSecond = async (ids: string[]) => {
    if (!secondEnabled || !SECOND_ROLES.includes(session.role) || !ids.length || secondBusy) return;
    setSecondBusy(true);
    try { await api.secondPass(jobId, ids); setSecondAsk(null); load(); onChanged(); }
    catch { toast(SECOND.startErr, 'err'); }
    finally { setSecondBusy(false); }
  };

  /** Blind summary draft (SIL 4.1): the criteria the CV meets, in the job's own words. The recruiter edits it before the client sees it. */
  const blindSummary = () => ev.score.must_haves.filter((m) => m.verdict === 'met').map((m) => `• ${m.text}`).join('\n');
  const menu: MenuItem[] = [
    { id: 'band', label: S.changeBand, icon: 'sliders', onSelect: () => { setBand(current); setBandWhy(''); setBandOpen(true); } },
    ...(cfg.guest.always_blind ? [{ id: 'blind', label: S.blindCv, icon: 'eye' as const, onSelect: () => { setBlindText(blindSummary()); setBlindOpen(true); } }] : []),
    ...(canErase ? [{ id: 'erase', label: S.eraseAction, icon: 'trash' as const, danger: true, onSelect: () => setEraseOpen(true) }] : []),
  ];

  const musts = ev.score.must_haves;
  const met = musts.filter((m) => m.verdict === 'met');
  const part = musts.filter((m) => m.verdict === 'partial');
  const miss = musts.filter((m) => m.verdict !== 'met' && m.verdict !== 'partial');
  const quoteOf = (m: MustHave) => { const id = m.line_ids[0]; return id ? ev.lines.find((l) => l.id === id)?.text : undefined; };
  // One flat list (missing, partly met, met): each group's first line carries the group name, drawn by CSS, so the pane has one shape whatever the mix.
  const shown = [...miss, ...part, ...(metOpen ? met : [])];
  const groupOf = (m: MustHave) => (m.verdict === 'met' ? S.metWord : m.verdict === 'partial' ? S.partly : S.evMissing);
  const item = (m: MustHave, i: number) => <MustItem key={m.id} m={m} quote={quoteOf(m)} group={i === 0 || groupOf(shown[i - 1]) !== groupOf(m) ? groupOf(m) : undefined} onCite={jump} />;

  const nums = (re: RegExp) => { const m = re.exec(ev.score.reason); return m ? m.slice(1).map(Number) : null; };
  const partLabel = (p: ScorePart): string => {
    const y = (yearsRe.exec(p.detail ?? '') ?? yearsRe.exec(ev.score.reason))?.slice(1).map(Number) ?? null, sk = nums(/(\d+)\s*\/\s*(\d+)\s*skills/i), ni = nums(/(\d+)\s*\/\s*(\d+)\s*nice/i);
    if (p.part === 'years') return y ? S.yearsFact(Math.round(y[0] * 10) / 10, y[1]) : S.partFact(S.partYears, num1(p.points), p.max);
    if (p.part === 'skills') return sk ? S.skillsFact(sk[0], sk[1]) : S.partFact(S.partSkills, num1(p.points), p.max);
    return ni ? S.niceFact(ni[0], ni[1]) : S.partFact(S.partNice, num1(p.points), p.max);
  };
  const masked = Object.values(ev.pii_counts).reduce((a, b) => a + b, 0);
  const benchDays = ev.bench_rolloff_date ? Math.max(0, Math.ceil((new Date(`${ev.bench_rolloff_date}T00:00:00+07:00`).getTime() - Date.now()) / 86_400_000)) : 0;

  return (
    <>
    <SlideOver title={ev.alias ?? ev.display_name} meta={ev.alias ? <span className="muted" data-quote>{ev.display_name}</span> : undefined} onClose={onClose}
      footer={<>
        {needWhy && whyOpen && !blockCause && <div className="ev-foot-why"><WhyBox label={S.evWhyLabel} value={why} onChange={setWhy} rows={2} /></div>}
        {blockCause}
        {shortlisted
          ? <Button variant="primary" icon="check" className="ev-on" data-primary="" aria-pressed="true" disabled={viewer} onClick={() => onShortlist(false)}>{S.onShortlist}</Button>
          : <Button variant="primary" icon="plus" data-primary="" disabled={!!blockCause || (needWhy && whyOpen && Array.from(why.trim()).length < 20)} onClick={add}>{S.addToShortlist}</Button>}
      </>}>
      <section className="ev-card" aria-label={S.tabEvidence}>
        <header className="ev-card-head">
          <div className="ev-card-score">
            <BandChip band={current} score={manual ? null : ev.score.score} keyword={kw && !manual} />
            {secondEnabled && sp?.status === 'done' && <SecondChip sp={sp} size="md" />}
            {ev.codility && <span className={`ingest mono num ${ev.codility.pass ? '' : 'ingest-warn'}`} data-ds="codility" title={S.evTipCodility}>{EV_DS.codility(ev.codility.pass, ev.codility.score, ev.codility.age_days)}</span>}
            {(ev.lock || ev.codility) && lock !== 'soft' && <span className={`ingest mono ${lock === 'hard' ? 'ingest-lock' : ''}`} data-ds="pod-lock" title={lock === 'hard' ? EV_DS.hardLockedWhy : undefined}>{lock === 'hard' ? EV_DS.hardLocked : lock === 'placed' ? EV_DS.placed : EV_DS.available}</span>}
            {ev.bench_rolloff_date && <span className="ingest mono num" data-ds="bench" title={S.evTipBench}>{EV_DS.bench(benchDays, dsDate(ev.bench_rolloff_date))}</span>}
            {ev.agency && <span className="ingest mono num" data-ds="agency" title={S.evTipAgency}>{EV_DS.agency(ev.agency, ev.owned_until ? dsDate(ev.owned_until) : '--')}</span>}
            {lock === 'soft' && <span className="ev-collision" role="note" data-ds="collision">{EV_DS.softLocked}{ev.lock?.message ? ` · ${ev.lock.message}` : ''}</span>}
            {secondEnabled && sp?.status === 'done' && (
              <button className="ev-compare" type="button" onClick={() => {
                const header = secondSection.current?.querySelector<HTMLButtonElement>('button[aria-expanded]');
                if (header?.getAttribute('aria-expanded') === 'false') header.click();
                header?.focus({ preventScroll: true });
                // Scroll after the disclosure has added its reasons to the layout.
                requestAnimationFrame(() => header?.scrollIntoView?.({ block: 'start' }));
              }}>{S.compareScores}</button>
            )}
            {secondEnabled && <SecondCheckStatus sp={sp} />}
            {canRunSecond && <Button size="sm" className="ev-second-action" icon="shield" busy={secondBusy} onClick={() => void askSecond()}>{S.secTitle}</Button>}
            <Menu label={S.more} icon="more" iconOnly items={menu} />
          </div>
        </header>
        <div className="ev-card-body">
          {finding && <IntegrityReport integrity={finding} review={rev} busy={busy} onJump={jump} onReview={(d, n) => void review(d, n)} />}
          {excludeWhy !== null && !rev && (
            <div className="ev-hitl">
              <WhyBox label={S.excludeWhy} value={excludeWhy} onChange={setExcludeWhy} rows={2} />
              <Button icon="x" disabled={busy || excludeWhy.trim().length < 20} onClick={() => void review('confirmed', excludeWhy)}>{S.evExclude}</Button>
            </div>
          )}
          {manual && <Facts title={S.noReadable} tone="lock" icon="file" items={[S.needsOcr]} />}
          {partial && <div className="ev-line ev-line-warn"><Ingest ev={ev} onRaw={() => setTab('masked')} /></div>}
          {(ev.overridden_band || ev.flags.includes('years_inconsistent') || ev.flags.includes('duplicate')) && (
            <div className="row wrap">
              {ev.overridden_band && <Tag icon="sliders" title={ev.override?.reason ?? undefined}>{S.bandWas(ev.original_band, ev.overridden_band)}{ev.override ? ` · ${roleLabel(ev.override.by_role)} · ${fmtTime(ev.override.at).text}` : ''}</Tag>}
              {ev.flags.includes('years_inconsistent') && !finding?.findings.some((f) => f.kind === 'years_inconsistent') && <Flag>{S.yearsDiffer}</Flag>}
              {ev.flags.includes('duplicate') && <Flag tone="info">{S.duplicate}</Flag>}
            </div>
          )}
          <Segmented<Tab> label={S.paneViews} size="sm" value={tab} onChange={(t) => { setTab(t); if (t === 'masked') fire('ai_input.opened', { cv_id: cvId }); }} options={[{ id: 'evidence', label: S.tabEvidence }, { id: 'masked', label: S.tabMasked }, ...(ev.file?.available ? [{ id: 'original' as Tab, label: S.tabOriginal }] : [])]} />
          {tab === 'original' && ev.file?.available ? <OriginalFile cvId={cvId} file={ev.file} /> : tab === 'evidence' ? (
            <>
              {!manual && musts.length > 0 && (
                <div className="ev-must" data-testid="musthaves">
                  <MustMeter met={met.length} total={musts.length} partial={part.length} label={S.mustLabel} />
                  <button type="button" className="disc-btn ev-met-toggle" aria-expanded={metOpen} disabled={met.length === 0} onClick={() => setMetOpen(!metOpen)}><Icon name={metOpen ? 'chevron-down' : 'chevron-right'} size={14} />{S.metN(met.length)}</button>
                  <ul className="crit-list ev-flat">{shown.map(item)}</ul>
                </div>
              )}
              {!manual && ev.score.parts.filter((p) => p.part !== 'must_haves').length > 0 && (
                <div className="ev-parts">
                  {ev.score.parts.filter((p) => p.part !== 'must_haves').map((p) => (
                    <Disclosure key={p.part} label={partLabel(p)}>
                      {p.evidence.length === 0 ? <span className="muted">{S.noCitation}</span> : (
                        <ul className="ev-cites">{p.evidence.map((s, i) => <li key={i}><button type="button" className="ev-cite mono num" title={citeTitle(s.line_id)} onClick={() => jump(s.line_id)}>{spanLabel(s.line_id)}</button><span data-quote>{s.quote}</span></li>)}</ul>
                      )}
                    </Disclosure>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="ev-masked">
              <div className="ev-cv mono" data-quote aria-label={S.tabMasked}>
                {ev.masked_lines.map((l) => (
                  <div key={l.id} ref={(el) => { lineRefs.current[l.id] = el; }} className={`ev-cv-line ${hit === l.id ? 'hit' : ''}`}>
                    <span className="ev-ln num">{spanLabel(l.id)}</span><span><Masked text={l.text} /></span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>
      <div className="ev-more" ref={secondSection}>
        {secondEnabled && sp?.status === 'done' && (
          <SecondCheckSection sp={sp} first={musts} onJump={jump} review={rev} busy={busy} onReview={(d, n) => void review(d, n)} />
        )}
        {isFde && (
          <Disclosure label={S.audit} icon="activity">
            <dl className="ev-audit mono" data-ds="audit">
              {/* Only values the payload carries; a design-system key the API has no field for shows a dash, never a made-up value. */}
              <dt>model</dt><dd>{ev.extraction.model ?? '—'}</dd>
              <dt>rule_version</dt><dd>{ev.score.rule_version || '—'}</dd>
              <dt>screened_by</dt><dd>{ev.extraction.screened_by || '—'}</dd>
              <dt>cache_hit</dt><dd>{ev.extraction.cache_hit ? <span data-ds="cache" title={S.tipCached}>{DS.cachedInstant}</span> : 'false'}</dd>
              <dt>pii</dt><dd><span data-ds="pii" title={S.evTipPii(masked)}>{DS.piiRedacted}</span></dd>
              <dt>scan</dt><dd><span data-ds="scan" title={S.evTipScan}>{EV_DS.scanPass(masked)}</span></dd>
              {!partial && <><dt>parsed</dt><dd><Ingest ev={ev} onRaw={() => setTab('masked')} /></dd></>}
              {ev.english && <><dt>english</dt><dd><span data-ds="english" title={S.evTipEnglish}>{EV_DS.english(ev.english)}</span></dd></>}
              <dt>rls</dt><dd><span data-ds="rls" title={S.evTipRls}>{DS.rlsVerified}</span></dd>
              <dt>{EV_DS.auditKeys[0]}</dt><dd>—</dd>
              <dt>{EV_DS.auditKeys[1]}</dt><dd>{ev.extraction.prompt_hash ?? '—'}</dd>
              <dt>{EV_DS.auditKeys[2]}</dt><dd>{musts.find((m) => m.line_ids[0])?.line_ids[0] ?? '—'}</dd>
              <dt>{EV_DS.auditKeys[3]}</dt><dd>{ev.raw_sha256 ?? '—'}</dd>
            </dl>
          </Disclosure>
        )}
      </div>
    </SlideOver>
      {bandOpen && (
        <Modal title={S.changeBand} onClose={() => setBandOpen(false)}
          footer={<><Button onClick={() => setBandOpen(false)}>{S.cancel}</Button><Button variant="primary" data-primary="" disabled={busy || band === current || bandWhy.trim().length < 20} onClick={() => void saveBand()}>{S.evSave}</Button></>}>
          <label className="field"><span className="field-label">{S.newBand}</span>
            <select className="select" value={band} onChange={(e) => setBand(e.target.value as Band)}>{(['A', 'B', 'C', 'D'] as Band[]).map((b) => <option key={b} value={b}>{S.bandOpt(b)}</option>)}</select>
          </label>
          <WhyBox label={S.evWhyLabel} value={bandWhy} onChange={setBandWhy} />
        </Modal>
      )}
      {eraseOpen && (
        <Modal title={S.eraseTitle(ev.display_name)} onClose={() => setEraseOpen(false)}
          footer={<><Button onClick={() => setEraseOpen(false)}>{S.cancel}</Button><Button variant="danger" icon="trash" data-primary="" disabled={busy} onClick={() => void erase()}>{S.erase}</Button></>}>
          <ul className="facts-list">{S.eraseFacts.map((f) => <li key={f}>{f}</li>)}</ul>
        </Modal>
      )}
      {secondAsk && <SecondCheckConfirm people={[ev]} est={secondAsk} model={shortModel(cfg.second_pass?.model ?? 'sonnet')} busy={secondBusy} onCancel={() => setSecondAsk(null)} onRun={(ids) => void runSecond(ids)} />}
      {blindOpen && (
        <Drawer title={`${S.blindCv} · ${ev.display_name}`} width={960} testId="drawer" onClose={() => setBlindOpen(false)}
          footer={<>
            <Button icon="refresh" title={S.evTipBlindPdf} onClick={() => setBlindText(blindSummary())}><span data-ds="blind">{EV_DS.blindRegenerate(cfg.ui.brand.productName.split(' ')[0])}</span></Button>
            <Button variant="primary" icon="plus" data-primary="" disabled={!!blockCause} onClick={() => { if (!shortlisted) add(); setBlindOpen(false); }}><span data-ds="blind">{EV_DS.blindAdd}</span></Button>
          </>}>
          <div className="ev-blind">
            <div className="ev-cv mono" data-quote aria-label={S.tabMasked}>
              {ev.masked_lines.map((l) => <div key={l.id} className="ev-cv-line"><span className="ev-ln num">{spanLabel(l.id)}</span><span><Masked text={l.text} /></span></div>)}
            </div>
            <textarea className="textarea ev-blind-text" aria-label={S.blindCv} value={blindText} onChange={(e) => setBlindText(e.target.value)} />
          </div>
        </Drawer>
      )}
    </>
  );
}
