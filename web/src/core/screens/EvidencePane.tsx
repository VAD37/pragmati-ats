import { useCallback, useEffect, useRef, useState } from 'react';
import { api, fire } from '../api';
import type { Band, ErasureReceipt, Evidence, IntegrityReview, ScorePart, SecondPassEstimate } from '../types';
import { useApp } from '../state';
import { BandBadge, ErrorState, HiddenChips, IngestBadge, Tabs } from '../components/ui';
import { isKw, num1, partLabel, round5, shortModel, spanLabel } from '../util';
import { DEG, FALLBACK_LINE, INTEG, S, SECOND } from '../strings';
import { IntegrityReport } from './IntegrityReport';
import { SECOND_ROLES, SecondCheckConfirm, SecondCheckSection } from './SecondCheck';

function Card({ part, ev, onSpan }: { part: ScorePart; ev: Evidence; onSpan: (id: string) => void }) {
  const ai = ev.score.screened_by === 'ai';
  const missing = part.part === 'must_haves' ? ev.score.must_haves.filter((m) => m.verdict === 'not_found') : [];
  return (
    <section className={`card-ai ${ai ? '' : 'det'}`} aria-label={partLabel(part.part)}>
      <header>
        <strong className="grow">{partLabel(part.part)}</strong>
        <span className="num mono">{num1(part.points)}/{part.max}</span>
        {!ai && <span className="pill-keyword" title={DEG.tooltip}>{DEG.chip}</span>}
      </header>
      <div className="body">
        <div><span className="field-label">Claim</span>{part.detail}</div>
        <div>
          <span className="field-label">Source Span</span>
          {part.evidence.length === 0 && <span className="muted">{S.noQuote}</span>}
          <div className="stack" style={{ gap: 'var(--prg-space-2)' }}>
            {part.evidence.map((s, i) => (
              <div key={i} className="stack" style={{ gap: 2 }}>
                <span><button className="span-chip" onClick={() => onSpan(s.line_id)} title="Scroll the CV to this line">{spanLabel(s.line_id)}</button></span>
                <span className="quote">“<HiddenChips text={s.quote} />”</span>
              </div>
            ))}
          </div>
        </div>
        {(missing.length > 0 || part.evidence.length === 0) && (
          <div className="missing">
            <strong>Missing signals</strong>
            {missing.map((m) => <div key={m.id}>Missing: {m.text}</div>)}
            {missing.length === 0 && <div>Missing: nothing in the CV supports this part.</div>}
          </div>
        )}
      </div>
    </section>
  );
}

function Masked({ text }: { text: string }) {
  return <>{text.split(/(\[[A-Z_]+\])/g).map((p, i) => (/^\[[A-Z_]+\]$/.test(p) ? <span key={i} className="ph">{p}</span> : <span key={i}>{p}</span>))}</>;
}

export function EvidencePane({ cvId, jobId, shortlisted, onShortlist, onClose, onChanged }: { cvId: string; jobId: string; shortlisted: boolean; onShortlist: (on: boolean) => void; onClose: () => void; onChanged: () => void }) {
  const { toast, session, cfg } = useApp();
  const [secondAsk, setSecondAsk] = useState<SecondPassEstimate | null>(null);
  const [secondBusy, setSecondBusy] = useState(false);
  const [eraseOpen, setEraseOpen] = useState(false);
  const [receipt, setReceipt] = useState<ErasureReceipt | null>(null);
  const [ev, setEv] = useState<Evidence | null>(null);
  const [err, setErr] = useState(false);
  const [tab, setTab] = useState<'evidence' | 'ai'>('evidence');
  const [hit, setHit] = useState<string | null>(null);
  const [band, setBand] = useState<Band>('B');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [rev, setRev] = useState<IntegrityReview | null>(null);
  const lineRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const load = useCallback(() => {
    setErr(false);
    api.evidence(cvId, jobId).then((e) => {
      setEv(e); setBand(e.overridden_band ?? e.score.band);
      const flaggedAny = e.integrity?.status === 'flagged' || e.second_pass?.integrity?.status === 'flagged';
      if (flaggedAny) {
        const had = e.integrity?.reviewed ?? e.second_pass?.integrity?.reviewed;
        if (had) setRev(had);
        else api.integrity(jobId).then((r) => setRev(r.flagged.find((x) => x.cv_id === cvId)?.reviewed ?? null)).catch(() => undefined);
      }
    }).catch(() => setErr(true));
  }, [cvId, jobId]);
  useEffect(() => { setEv(null); setRev(null); setHit(null); setTab('evidence'); setReason(''); load(); fire('reason.opened', { cv_id: cvId }); }, [cvId, jobId, load]);

  const pendingSecond = ev?.second_pass?.status === 'pending';
  useEffect(() => {
    if (!pendingSecond) return;
    const t = setTimeout(() => { api.evidence(cvId, jobId).then(setEv).catch(() => undefined); }, 1000);
    return () => clearTimeout(t);
  }, [pendingSecond, ev, cvId, jobId]);
  const askSecond = async () => {
    try { setSecondAsk(await api.secondPass(jobId, [cvId], true)); } catch { toast(SECOND.estimateErr, 'err'); }
  };
  const runSecond = async () => {
    setSecondBusy(true);
    try { await api.secondPass(jobId, [cvId]); setSecondAsk(null); toast(SECOND.started); load(); onChanged(); }
    catch { toast(SECOND.startErr, 'err'); }
    setSecondBusy(false);
  };

  const goSpan = (id: string) => {
    setHit(id); fire('span.opened', { cv_id: cvId, line_id: id });
    lineRefs.current[id]?.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
  };
  const jump = (id: string) => { setTab('evidence'); setTimeout(() => goSpan(id), 0); };
  const review = async (decision: 'confirmed' | 'cleared', note: string) => {
    setBusy(true);
    try { await api.reviewIntegrity(cvId, decision, note); toast(INTEG.saved); load(); onChanged(); }
    catch { toast(INTEG.saveErr, 'err'); }
    setBusy(false);
  };
  const need20 = band === 'C' || band === 'D';
  const reasonOk = need20 ? reason.trim().length >= 20 : reason.trim().length >= 10;
  const current = ev ? ev.overridden_band ?? ev.score.band : 'B';
  const save = async () => {
    setBusy(true);
    try { await api.override(cvId, jobId, band, reason.trim()); toast(`Band set to ${band}. Logged.`); setReason(''); load(); onChanged(); }
    catch { toast(`Band change did not save. ${S.nothingLost}`, 'err'); }
    setBusy(false);
  };

  const erase = async () => {
    if (ev?.candidate_id == null) return;
    setBusy(true);
    try { setReceipt(await api.eraseCandidate(ev.candidate_id)); onChanged(); }
    catch { toast(`Erasure did not run. ${S.nothingLost}`, 'err'); setEraseOpen(false); }
    setBusy(false);
  };
  const canErase = (session.role === 'fde' || session.role === 'admin') && ev?.candidate_id != null && !ev.flags.includes('erased');

  if (err) return <aside className="pane-inspector"><ErrorState what={S.evidenceErr} onRetry={load} /></aside>;
  if (!ev) return <aside className="pane-inspector" aria-busy><div className="stack" style={{ padding: 'var(--prg-gutter)' }}>{[0, 1, 2, 3].map((i) => <div key={i} className="skel" style={{ height: 56, margin: 0 }} />)}</div></aside>;

  const manual = ev.score.screened_by === 'needs_person';
  const kw = isKw({ screened_by: ev.score.screened_by });
  const fb = ev.extraction.fallback_reason;
  const injLine = ev.masked_lines.find((l) => /ignore (all|previous)|instruction|system prompt|rank this/i.test(l.text));
  const injSpan = injLine ? spanLabel(injLine.id) : 'the CV';
  const flagged = ev.integrity?.status === 'flagged';
  const has = (k: string) => !!ev.integrity?.findings.some((f) => f.kind === k);
  const injected = ev.flags.includes('prompt_injection') && !has('prompt_injection');
  return (
    <aside className="pane-inspector" aria-label="CV evidence">
      <div style={{ padding: 'var(--prg-space-3) var(--prg-space-4)', borderBottom: '1px solid var(--prg-border-default)' }} className="stack">
        <div className="row">
          <h2 className="grow">{ev.display_name}</h2>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close evidence pane">{S.closeEvidence}</button>
        </div>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          <BandBadge band={current} score={ev.score.score} manual={manual} keyword={kw} />
          {ev.overridden_band && <span className="badge">Was {ev.original_band}, changed by a person · reason logged</span>}
          <span className="badge badge-ai" title="Masked before any AI call">{S.piiRedacted}</span>
          {ev.score.screened_by === 'ai' && <span className="badge badge-ai" title="Model that read the masked CV">{ev.extraction.model ?? 'Mock replies'}</span>}
          <IngestBadge ingest={manual ? 'needs_ocr' : 'complete'} />
        </div>
        <p className="sec" style={{ margin: 0 }}>{manual ? S.manualBody : kw ? ev.score.reason.replace(/^\s*\d{1,3}\s*·\s*/, '') : ev.score.reason}</p>
        {current === 'D' && !manual && !shortlisted && <div className="muted" role="note">{S.bandDNote}</div>}
        <div className="row">
          {shortlisted
            ? <><span className="badge badge-ok">{S.onShortlist}</span><button className="btn btn-ghost btn-sm" onClick={() => onShortlist(false)}>{S.remove}</button></>
            : <button className="btn btn-primary" onClick={() => onShortlist(true)}>{S.addToShortlist}</button>}
        </div>
      </div>
      {ev.integrity && (
        <div style={{ padding: flagged ? 'var(--prg-space-3) var(--prg-space-4) 0' : '0 var(--prg-space-4)' }}>
          <IntegrityReport integrity={ev.integrity} review={rev} busy={busy} onJump={jump} onReview={(d, n) => void review(d, n)} />
        </div>
      )}
      {ev.flags.includes('years_inconsistent') && !has('years_inconsistent') && <div className="banner banner-warn" role="note" style={{ height: 'auto', padding: 'var(--prg-space-2) var(--prg-space-4)' }}>{(ev as { years_check?: { claimed: number; dated: number } }).years_check ? `The CV claims ${(ev as { years_check?: { claimed: number; dated: number } }).years_check!.claimed} years; its dated roles add up to ${(ev as { years_check?: { claimed: number; dated: number } }).years_check!.dated}. Check the dates.` : 'The CV claims more years than its dated roles show. Check the dates.'}</div>}
      {(ev as { duplicate_note?: string }).duplicate_note && <div className="muted" role="note" style={{ padding: '0 var(--prg-space-4)' }}>{(ev as { duplicate_note?: string }).duplicate_note}</div>}
      {injected && (
        <div className="banner banner-warn" role="alert" style={{ height: 'auto', padding: 'var(--prg-space-2) var(--prg-space-4)' }}>
          {S.injectedBanner(injSpan)}
        </div>
      )}
      <Tabs value={tab} onChange={(t) => { setTab(t); if (t === 'ai') fire('ai_input.opened', { cv_id: cvId }); }} tabs={[{ id: 'evidence', label: 'Evidence' }, { id: 'ai', label: 'What the AI saw' }]} />
      <div style={{ flex: 1, minHeight: 0, overflow: 'auto', padding: 'var(--prg-space-3) var(--prg-space-4)' }} className="stack">
        {tab === 'evidence' ? (
          <>
            {cfg.second_pass?.enabled !== false && <SecondCheckSection sp={ev.second_pass} canRun={SECOND_ROLES.includes(session.role)} runBusy={secondBusy} onRun={() => void askSecond()} onJump={jump} review={rev} busy={busy} onReview={(d, n) => void review(d, n)} />}
            {!manual && kw && <div className="missing" role="note">{fb && !['ai_off', 'ai_quota', 'budget'].includes(fb) ? `Scored by keyword rules: ${FALLBACK_LINE[fb] ?? fb}. About ${round5(ev.score.score)} of 100 keyword points, rounded: treat the band as rough.` : DEG.evidenceTop(round5(ev.score.score))}</div>}
            {!manual && !kw && ev.score.fit != null && (
              <section className="card-ai" aria-label="Fit">
                <header><strong className="grow">{S.fitLabel}</strong><span className="num mono">{ev.score.fit}/100</span></header>
                <div className="body">
                  {ev.score.fit_reason && <div>{ev.score.fit_reason}</div>}
                  {ev.score.fit_capped && <div className="missing" role="note">{ev.score.fit_capped === 'gaming_flag' ? S.fitCapGaming : S.fitCapEvidence}</div>}
                  {(ev.score.fit_evidence ?? []).map((s, i) => (
                    <div key={i} className="stack" style={{ gap: 2 }}>
                      <span><button className="span-chip" onClick={() => goSpan(s.line_id)} title="Scroll the CV to this line">{spanLabel(s.line_id)}</button></span>
                      <span className="quote">“<HiddenChips text={s.quote} />”</span>
                    </div>
                  ))}
                  <span className="muted">{S.fitNote}{ev.score.checklist_score != null ? ` ${S.checklistScore(ev.score.checklist_score)}.` : ''}</span>
                </div>
              </section>
            )}
            {manual ? (
              <div className="missing"><strong>D · Manual Review Required.</strong> {S.manualBody}</div>
            ) : (
              ev.score.parts.map((p) => <Card key={p.part} part={p} ev={ev} onSpan={goSpan} />)
            )}
            <div>
              <span className="field-label">Raw CV ({ev.lines.length} lines)</span>
              <div className="mono-box" style={{ maxHeight: 220 }} aria-label="Raw CV">
                {ev.lines.map((l) => (
                  <div key={l.id} ref={(el) => { lineRefs.current[l.id] = el; }} className={`cv-line ${hit === l.id ? 'hit' : ''}`}>
                    <span className="ln">{spanLabel(l.id)}</span><span>{l.text}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="card stack" style={{ padding: 'var(--prg-space-3)' }}>
              <span className="field-label">{S.changeBand}</span>
              <div className="row">
                <select className="select" aria-label="New band" value={band} onChange={(e) => setBand(e.target.value as Band)}>
                  {(['A', 'B', 'C', 'D'] as Band[]).map((b) => <option key={b} value={b}>Band {b}</option>)}
                </select>
                <span className="muted">from {current}</span>
              </div>
              <textarea className="textarea" rows={2} aria-label="Reason" placeholder={need20 ? S.whyPlaceholder : 'Why'} value={reason} onChange={(e) => setReason(e.target.value)} />
              {need20 && reason.length > 0 && !reasonOk && <span className="field-err num">{reason.trim().length}/20 characters</span>}
              <div><button className="btn btn-primary" disabled={busy || band === current || !reasonOk} onClick={save}>{S.saveBand}</button></div>
            </div>
            {canErase && (
              <div className="card stack" style={{ padding: 'var(--prg-space-3)', borderColor: 'var(--prg-band-d-border)' }}>
                <span className="field-label">Danger</span>
                <span className="muted">{S.eraseBody}</span>
                <div><button className="btn btn-danger" onClick={() => setEraseOpen(true)}>{S.eraseAction}</button></div>
              </div>
            )}
          </>
        ) : (
          <>
            <div className="stack" style={{ gap: 4 }}>
              <span className="badge badge-ai">{ev.masked_lines.length} lines sent · {Object.values(ev.pii_counts).reduce((a, b) => a + b, 0)} details masked</span>
              <span className="mono muted num">{Object.entries(ev.pii_counts).map(([k, v]) => `${k[0].toUpperCase()}${k.slice(1).toLowerCase()} ${v}`).join(' · ') || S.nothingMasked}</span></div>
            <div className="mono-box" aria-label="Masked text the AI saw" style={{ maxHeight: 'none' }}>
              {ev.masked_lines.map((l) => <div key={l.id} className="cv-line"><span className="ln">{spanLabel(l.id)}</span><span><Masked text={l.text} /></span></div>)}
            </div>
          </>
        )}
      </div>
      {secondAsk && <SecondCheckConfirm n={1} est={secondAsk} model={shortModel(cfg.second_pass?.model ?? 'sonnet')} busy={secondBusy} onCancel={() => setSecondAsk(null)} onRun={() => void runSecond()} />}
      {eraseOpen && (
        <div className="scrim"><div className="modal w440" role="dialog" aria-label={S.eraseAction}>
          <header><h2>{receipt ? S.eraseDone : S.eraseTitle}</h2></header>
          <div className="body stack">
            {receipt ? (<>
              <span>{S.eraseReceipt}</span>
              <span className="mono num">{receipt.receipt} · {receipt.candidate_ref}</span>
              <span className="mono muted" style={{ wordBreak: 'break-all' }}>SHA-256 {receipt.record_sha256}</span>
            </>) : <span>{S.eraseConfirm}</span>}
          </div>
          <footer>
            {receipt
              ? <button className="btn btn-primary" onClick={() => { setEraseOpen(false); setReceipt(null); onClose(); }}>{S.back}</button>
              : <><button className="btn btn-secondary" onClick={() => setEraseOpen(false)}>{S.back}</button><button className="btn btn-danger" disabled={busy} onClick={() => void erase()}>{S.eraseAction}</button></>}
          </footer>
        </div></div>
      )}
    </aside>
  );
}
