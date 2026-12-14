import { useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api, ApiError } from '../api';
import type { Guest, GuestProfile, ScorePart } from '../types';
import { useApp } from '../state';
import { BandBadge } from '../components/ui';
import { countdown, partLabel, spanLabel } from '../util';

const partsOf = (p: GuestProfile): ScorePart[] => (Array.isArray(p.evidence) ? p.evidence : p.evidence?.parts ?? []);
const needsReason = (a: string) => /decline|pass/i.test(a);

export function GuestPage() {
  const { token = '' } = useParams();
  const { cfg } = useApp();
  const [g, setG] = useState<Guest | null>(null);
  const [gone, setGone] = useState<string | null>(null);
  const [cur, setCur] = useState(0);
  const [answered, setAnswered] = useState<Record<string, string>>({});
  const [ask, setAsk] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const [now, setNow] = useState(Date.now());
  const [err, setErr] = useState<string | null>(null);
  const standalone = cfg.tenant_mode === 'standalone';

  useEffect(() => {
    api.guest(token).then(setG).catch((e: unknown) => {
      const s = (e as { status?: number }).status ?? (e instanceof ApiError ? e.status : 0);
      setGone(s === 410 || s === 404 ? 'This link has expired or was revoked.' : 'This link could not be opened.');
    });
  }, [token]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(t); }, []);

  const p = g?.profiles[cur];
  const parts = useMemo(() => (p ? partsOf(p) : []), [p]);
  const actions = g?.actions?.length ? g.actions : cfg.ui.guestActions;
  const minReason = standalone ? 1 : 20;

  const send = async (action: string, why: string) => {
    if (!p) return;
    setErr(null);
    try { await api.guestAnswer(token, p.ref, action, why); setAnswered((a) => ({ ...a, [p.ref]: action })); setAsk(null); setReason(''); }
    catch { setErr('Your answer was not saved. Nothing was lost; try again.'); }
  };

  const Head = (
    <div className="guest-head">
      {!standalone && <div className="muted" style={{ marginBottom: 4 }}>{cfg.ui.brand.productName}</div>}
      <h1 className="sil-display-title">{g?.job_title ?? 'Review'}</h1>
    </div>
  );

  if (gone) return <div className="guest"><div className="guest-strip">Link unavailable</div>{Head}<div className="empty" role="alert"><strong>{gone}</strong><span className="muted">Ask the sender for a new link.</span></div></div>;
  if (!g || !p) return <div className="guest"><div className="guest-strip">Loading…</div><div className="empty muted">Loading…</div></div>;

  const expiry = countdown(g.expires_at, now);
  return (
    <div className="guest">
      <div className="guest-strip" role="status">
        <span>Read-Only Scoped Review</span><span>·</span><span className="num">Expires in {expiry}</span><span>·</span>
        <span>{g.compliance.masked_fields.join(', ')} masked{g.blind ? ' · identity stripped on the server' : ''}</span>
      </div>
      {Head}
      <div className="guest-body" style={{ alignItems: 'start' }}>
        <div style={{ gridColumn: '1 / -1' }} className="guest-list" role="group" aria-label="Candidates">
          {g.profiles.map((x, i) => (
            <button key={x.ref} className="guest-pick" aria-pressed={i === cur} onClick={() => { setCur(i); setAsk(null); }}>
              <strong>{x.ref}</strong><BandBadge band={x.band} score={x.score} />{answered[x.ref] && <span className="badge badge-ok">{answered[x.ref]}</span>}
            </button>
          ))}
        </div>
        <section className="card stack" aria-label="Candidate packet">
          <div className="row"><h2 className="grow">{p.ref}</h2><BandBadge band={p.band} score={p.score} /></div>
          <p className="sec">{p.reason}</p>
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <span className={`badge ${p.residual_pii_scan === 'PASS' ? 'badge-redacted' : 'badge-lock'}`}>Residual PII Scan: {p.residual_pii_scan}</span>
            <span className="badge badge-ai">PII Redacted Pre-Inference</span>
          </div>
          <div>
            <span className="field-label">Removed on the server</span>
            <div className="flags">{Object.entries(p.removed).map(([k, v]) => <span key={k} className="badge mono num">{k.replace(/_/g, ' ')} · {v}</span>)}</div>
          </div>
          <span className="muted">{g.compliance.pii_tokens_masked_count} identifying tokens masked in total.</span>
        </section>
        <section className="stack" aria-label="Evidence">
          {parts.map((s) => (
            <div key={s.part} className="card-ai">
              <header><strong className="grow">{partLabel(s.part)}</strong><span className="mono num">{s.points}/{s.max}</span></header>
              <div className="body">
                <div>{s.detail}</div>
                {s.evidence.map((e, i) => <div key={i} className="stack" style={{ gap: 2 }}><span className="mono muted">{spanLabel(e.line_id)}</span><span className="quote">“{e.quote}”</span></div>)}
                {!s.evidence.length && <div className="missing">Missing: no quote supports this part.</div>}
              </div>
            </div>
          ))}
        </section>
      </div>
      {ask && (
        <div className="scrim"><div className="modal w440" role="dialog" aria-label="Reason">
          <header><h2>{ask}: add a reason</h2></header>
          <div className="body">
            <textarea className="textarea" rows={3} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} aria-label="Reason" placeholder={standalone ? 'One line for the reason' : 'At least 20 characters'} />
            {reason.trim().length < minReason && <span className="field-err num">{reason.trim().length}/{minReason}</span>}
          </div>
          <footer><button className="btn btn-secondary" onClick={() => setAsk(null)}>Back</button><button className="btn btn-primary" disabled={reason.trim().length < minReason} onClick={() => void send(ask, reason.trim())}>Send</button></footer>
        </div></div>
      )}
      <div className="guest-bar">
        <span className="muted">{err ? <span className="field-err">{err}</span> : <>Reviewing as guest · scope: this shortlist only</>}</span>
        <div className="row">
          {actions.map((a) => {
            const cls = /approve|interview/i.test(a) ? 'btn-primary' : needsReason(a) ? 'btn-ghost' : 'btn-secondary';
            return <button key={a} className={`btn ${cls}`} disabled={!!answered[p.ref]}
              onClick={() => (needsReason(a) ? setAsk(a) : void send(a, ''))}>{a}</button>;
          })}
        </div>
      </div>
    </div>
  );
}
