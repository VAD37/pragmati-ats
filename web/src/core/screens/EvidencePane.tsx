import { useCallback, useEffect, useRef, useState } from 'react';
import { api, fire } from '../api';
import type { Band, Evidence, ScorePart } from '../types';
import { useApp } from '../state';
import { BandBadge, ErrorState, IngestBadge, Tabs } from '../components/ui';
import { partLabel, spanLabel } from '../util';
import { S } from '../strings';

function Card({ part, ev, onSpan }: { part: ScorePart; ev: Evidence; onSpan: (id: string) => void }) {
  const ai = ev.score.screened_by === 'ai';
  const missing = part.part === 'must_haves' ? ev.score.must_haves.filter((m) => m.verdict === 'not_found') : [];
  return (
    <section className={`card-ai ${ai ? '' : 'det'}`} aria-label={partLabel(part.part)}>
      <header>
        <strong className="grow">{partLabel(part.part)}</strong>
        <span className="num mono">{part.points}/{part.max}</span>
        {ai ? <span className="badge badge-ai">{ev.extraction.model ?? 'Mock replies'}</span> : <span className="pill-keyword">Keyword Match</span>}
      </header>
      <div className="body">
        <div><span className="field-label">Claim</span>{part.detail}</div>
        <div>
          <span className="field-label">Source Span</span>
          {part.evidence.length === 0 && <span className="muted">No quote found for this part, so it scored 0.</span>}
          <div className="stack" style={{ gap: 'var(--prg-space-2)' }}>
            {part.evidence.map((s, i) => (
              <div key={i} className="stack" style={{ gap: 2 }}>
                <span><button className="span-chip" onClick={() => onSpan(s.line_id)} title="Scroll the CV to this line">{spanLabel(s.line_id)}</button></span>
                <span className="quote">“{s.quote}”</span>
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

export function EvidencePane({ cvId, jobId, onClose, onChanged }: { cvId: string; jobId: string; onClose: () => void; onChanged: () => void }) {
  const { toast } = useApp();
  const [ev, setEv] = useState<Evidence | null>(null);
  const [err, setErr] = useState(false);
  const [tab, setTab] = useState<'evidence' | 'ai'>('evidence');
  const [why, setWhy] = useState(false);
  const [hit, setHit] = useState<string | null>(null);
  const [band, setBand] = useState<Band>('B');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const lineRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const load = useCallback(() => {
    setErr(false);
    api.evidence(cvId, jobId).then((e) => { setEv(e); setBand(e.overridden_band ?? e.score.band); }).catch(() => setErr(true));
  }, [cvId, jobId]);
  useEffect(() => { setEv(null); setHit(null); setTab('evidence'); setWhy(false); setReason(''); load(); fire('cv.opened', { cv_id: cvId, job_id: jobId }); }, [cvId, jobId, load]);

  const goSpan = (id: string) => {
    setHit(id); fire('span.opened', { cv_id: cvId, line_id: id });
    lineRefs.current[id]?.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
  };
  const need20 = band === 'C' || band === 'D';
  const reasonOk = need20 ? reason.trim().length >= 20 : reason.trim().length > 0;
  const current = ev ? ev.overridden_band ?? ev.score.band : 'B';
  const save = async () => {
    setBusy(true);
    try { await api.override(cvId, jobId, band, reason.trim()); toast(`Band set to ${band}. Logged.`); setReason(''); load(); onChanged(); }
    catch { toast('Could not save the band change', 'err'); }
    setBusy(false);
  };

  if (err) return <aside className="pane-inspector"><ErrorState what="Extraction failed: the evidence could not be loaded" onRetry={load} /></aside>;
  if (!ev) return <aside className="pane-inspector" aria-busy><div className="stack" style={{ padding: 'var(--prg-gutter)' }}>{[0, 1, 2, 3].map((i) => <div key={i} className="skel" style={{ height: 56, margin: 0 }} />)}</div></aside>;

  const manual = ev.score.screened_by === 'needs_person';
  const injected = ev.flags.includes('prompt_injection');
  return (
    <aside className="pane-inspector" aria-label="CV evidence">
      <div style={{ padding: 'var(--prg-space-3) var(--prg-space-4)', borderBottom: '1px solid var(--prg-border-default)' }} className="stack">
        <div className="row">
          <h2 className="grow">{ev.display_name}</h2>
          <button className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close evidence pane">{S.closeEvidence}</button>
        </div>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          <BandBadge band={current} score={ev.score.score} manual={manual} />
          {ev.overridden_band && <span className="badge">Original {ev.original_band}, changed by a person</span>}
          <span className="badge badge-ai" title="Masked before any AI call">PII Redacted Pre-Inference</span>
          <IngestBadge ingest={manual ? 'needs_ocr' : 'complete'} />
        </div>
        <div>
          <button className="btn btn-ghost btn-sm" aria-expanded={why} onClick={() => { setWhy(!why); if (!why) fire('reason.opened', { cv_id: cvId }); }}>Why this band?</button>
          {why && <p className="sec" style={{ marginTop: 4 }}>{ev.score.reason}</p>}
        </div>
      </div>
      {injected && (
        <div className="banner banner-warn" role="alert" style={{ height: 'auto', padding: 'var(--prg-space-2) var(--prg-space-4)' }}>
          This CV contains text that tries to instruct the AI. It was scored normally and that text never reached the prompt as an instruction.
        </div>
      )}
      <Tabs value={tab} onChange={(t) => { setTab(t); if (t === 'ai') fire('ai_input.opened', { cv_id: cvId }); }} tabs={[{ id: 'evidence', label: 'Evidence' }, { id: 'ai', label: 'What the AI saw' }]} />
      <div style={{ flex: 1, minHeight: 0, overflow: 'auto', padding: 'var(--prg-space-3) var(--prg-space-4)' }} className="stack">
        {tab === 'evidence' ? (
          <>
            {manual ? (
              <div className="missing"><strong>Manual Review Required.</strong> No readable text. Needs OCR or a person to read the file. This is not a score of 0.</div>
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
              <span className="field-label">Change the band (a person decides; logged)</span>
              <div className="row">
                <select className="select" aria-label="New band" value={band} onChange={(e) => setBand(e.target.value as Band)}>
                  {(['A', 'B', 'C', 'D'] as Band[]).map((b) => <option key={b} value={b}>Band {b}</option>)}
                </select>
                <span className="muted">from {current}</span>
              </div>
              <textarea className="textarea" rows={2} aria-label="Reason" placeholder={need20 ? 'Reason (at least 20 characters)' : 'Reason'} value={reason} onChange={(e) => setReason(e.target.value)} />
              {need20 && reason.length > 0 && !reasonOk && <span className="field-err num">{reason.trim().length}/20 characters</span>}
              <div><button className="btn btn-primary" disabled={busy || band === current || !reasonOk} onClick={save}>{S.saveBand}</button></div>
            </div>
          </>
        ) : (
          <>
            <div className="row"><span className="badge badge-ai">PII Redacted Pre-Inference</span>
              <span className="mono muted">{Object.entries(ev.pii_counts).map(([k, v]) => `${k}:${v}`).join('  ') || 'nothing masked'}</span></div>
            <div className="mono-box" aria-label="Masked text the AI saw" style={{ maxHeight: 'none' }}>
              {ev.masked_lines.map((l) => <div key={l.id} className="cv-line"><span className="ln">{spanLabel(l.id)}</span><span><Masked text={l.text} /></span></div>)}
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
