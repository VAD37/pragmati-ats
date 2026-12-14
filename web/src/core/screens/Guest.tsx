import { useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api, ApiError } from '../api';
import type { Guest, GuestProfile, ScorePart } from '../types';
import { useApp } from '../state';
import { BandBadge, HiddenChips } from '../components/ui';
import { countdown, partLabel, spanLabel } from '../util';
import { Wordmark } from '../tenantSlot';
import { DEG, S } from '../strings';

const partsOf = (p: GuestProfile): ScorePart[] => (Array.isArray(p.evidence) ? p.evidence : p.evidence?.parts ?? []);

export function GuestPage() {
  const { token = '' } = useParams();
  const { cfg, term } = useApp();
  const [g, setG] = useState<Guest | null>(null);
  const [gone, setGone] = useState<{ status?: string; at?: string; unit?: string | null; role?: string | null } | 'other' | null>(null);
  const [cur, setCur] = useState(0);
  const [answered, setAnswered] = useState<Record<string, string>>({});
  const [ask, setAsk] = useState<string | null>(null);
  const [change, setChange] = useState<string | null>(null); // an answer that needs "Change your answer?" first
  const [reason, setReason] = useState('');
  const [now, setNow] = useState(Date.now());
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api.guest(token).then(setG).catch((e: unknown) => {
      const s = (e as { status?: number }).status ?? (e instanceof ApiError ? e.status : 0);
      let d: Record<string, string | null> = {};
      try { d = (JSON.parse(String((e as Error).message)) as { detail?: Record<string, string | null> }).detail ?? {}; } catch { /* plain text body */ }
      setGone(s === 410 || s === 404 ? { status: d.status ?? undefined, at: d.at ?? undefined, unit: d.sender_unit, role: d.sender_role } : 'other');
    });
  }, [token]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(t); }, []);

  const p = g?.profiles[cur];
  const parts = useMemo(() => (p ? partsOf(p) : []), [p]);
  const actions = g?.actions?.length ? g.actions : cfg.ui.guestActions;
  const reasonMin = (a: string): number => cfg.guest.reason_min[a] ?? 0;
  const minReason = ask ? reasonMin(ask) : 0;
  const doneCount = Object.keys(answered).length;

  const send = async (action: string, why: string, revise = !!(p && answered[p.ref])) => {
    if (!p) return;
    setErr(null);
    try { await api.guestAnswer(token, p.ref, action, why, revise); const next = { ...answered, [p.ref]: action }; setAnswered(next); setAsk(null); setReason('');
      const nx = g?.profiles.findIndex((x, i) => i !== cur && !next[x.ref]) ?? -1;
      const after = g?.profiles.findIndex((x, i) => i > cur && !next[x.ref]) ?? -1;
      setCur(after >= 0 ? after : nx >= 0 ? nx : cur); setChange(null); }
    catch (e) {
      const st = (e as { status?: number }).status;
      let d = ''; try { d = String((JSON.parse(String((e as Error).message)) as { detail?: string }).detail ?? ''); } catch { d = ''; }
      setChange(null);
      setErr(st === 409 ? 'This was already answered. Use Change your answer to update it.' : st === 400 || st === 422 ? (d || 'That answer was not accepted. Check it and send again.') : S.guestNotSaved);
    }
  };

  const unit = g?.unit ?? term('unit', '');
  const Head = (
    <div className="guest-head">
      {cfg.guest.wordmark_header
        ? <div style={{ marginBottom: 4 }}><Wordmark id={cfg.ui.brand.wordmark} name={cfg.ui.brand.productName} /></div>
        : <div className="muted" style={{ marginBottom: 4 }}>{cfg.ui.brand.productName}</div>}
      <h1 className="prg-display-title">{g?.job_title ?? ''}</h1>
      {g && <div className="muted">{term('guest_prepared', 'Prepared for you · {n}').replace('{unit}', unit).replace('{n}', String(g.profiles.length))}</div>}
    </div>
  );
  const footer = term('footer', '');

  if (gone) {
    const info = gone === 'other' ? null : gone;
    const when = info?.at ? new Date(info.at).toLocaleString('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', hour12: false, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
    const sender = [info?.unit, info?.role].filter(Boolean).join(' · ');
    return (
      <div className="guest"><div className="guest-strip">{S.guestUnavailable}</div>{Head}
        <div className="empty" role="alert">
          <strong>{info?.status === 'revoked' ? `This link was revoked${when ? ` on ${when}` : ''}.` : info?.status === 'expired' ? `This link expired${when ? ` on ${when}` : ''}.` : S.guestGone}</strong>
          {sender && <div className="muted">Sent by {sender}</div>}
          <div>Ask them for a new link.</div>
        </div>
      </div>
    );
  }
  if (!g || !p) return <div className="guest"><div className="guest-strip">{S.guestLoading}</div><div className="empty muted">{S.guestLoading}</div></div>;

  const expiry = countdown(g.expires_at, now);
  return (
    <div className="guest">
      <div className="guest-strip" role="status"><span className="num">{term('guest_strip', 'Read-Only Scoped Review · Expires in {expiry}').replace('{expiry}', expiry)}</span></div>
      {Head}
      {g.disclosure && g.disclosure.keyword_only_count > 0 && <div className="banner banner-info" role="note" style={{ height: 'auto', padding: 'var(--prg-space-2) var(--prg-gutter)' }}>{term(g.disclosure.text_key, '{k} of {n} were ranked by keyword match. Quotes are from the CV.').replace('{k}', String(g.disclosure.keyword_only_count)).replace('{n}', String(g.profiles.length))}</div>}
      <div className="guest-body" style={{ alignItems: 'start' }}>
        <div style={{ gridColumn: '1 / -1' }} className="guest-list" role="group" aria-label="Candidates">
          {g.profiles.map((x, i) => (
            <button key={x.ref} className="guest-pick" aria-pressed={i === cur} onClick={() => { setCur(i); setAsk(null); }}>
              <strong>{x.ref}</strong>{x.held ? <span className="badge badge-lock">Held</span> : <BandBadge band={x.band} score={x.score} keyword={!!x.keyword_only} />}{answered[x.ref] && <span className="badge badge-ok">{answered[x.ref]}</span>}
            </button>
          ))}
        </div>
        {p.held ? (
          <section className="card stack" style={{ gridColumn: '1 / -1' }} aria-label="Held back" role="status">
            <h2>{p.ref}</h2>
            <p className="sec">{p.held_text ?? 'Held back for a privacy check — the sender has been notified'}</p>
          </section>
        ) : (<>
        <section className="card stack" aria-label="Candidate packet">
          <div className="row"><h2 className="grow">{p.ref}</h2><BandBadge band={p.band} score={p.score} keyword={!!p.keyword_only} />{p.keyword_only && <span className="pill-keyword" title={DEG.tooltip}>{DEG.chip}</span>}</div>
          <p className="sec">{p.keyword_only ? p.reason.replace(/^\s*\d{1,3}\s*·\s*/, '') : p.reason}</p>
          {p.band_note && <p className="muted" role="note">{p.band_note}</p>}
          <div className="row" style={{ flexWrap: 'wrap' }}>
            <span className={`badge ${p.residual_pii_scan === 'PASS' ? 'badge-redacted' : 'badge-lock'}`}>{p.residual_pii_scan === 'PASS' ? S.privacyPass : S.privacyFail}</span>
            <span className="badge badge-ai">{p.keyword_only ? S.hiddenBeforeSharing : S.hiddenBeforeAi}</span>
          </div>
          <div>
            <span className="field-label">Hidden before sharing</span>
            <div>{Object.keys(p.removed).map((k) => k.replace(/_/g, ' ')).join(', ') || 'name, phone, email, salary'}</div>
          </div>
        </section>
        <section className="stack" aria-label="Evidence">
          {parts.map((s) => (
            <div key={s.part} className="card-ai">
              <header><strong className="grow">{partLabel(s.part)}</strong><span className="mono num">{s.points}/{s.max}</span>{p.keyword_only && <span className="pill-keyword">{DEG.chip}</span>}</header>
              <div className="body">
                <div>{s.detail}</div>
                {s.evidence.map((e, i) => <div key={i} className="stack" style={{ gap: 2 }}><span className="mono muted">{spanLabel(e.line_id)}</span><span className="quote">“<HiddenChips text={e.quote} />”</span></div>)}
                {!s.evidence.length && <div className="missing">Missing: no quote in the CV supports this part.</div>}
              </div>
            </div>
          ))}
        </section>
        </>)}
      </div>
      {ask && (
        <div className="scrim"><div className="modal w440" role="dialog" aria-label="Reason">
          <header><h2>{ask}: add a reason</h2></header>
          <div className="body">
            <textarea className="textarea" rows={3} autoFocus value={reason} onChange={(e) => setReason(e.target.value)} aria-label="Reason" placeholder={minReason > 1 ? `At least ${minReason} characters` : 'One line for the reason'} />
            {reason.trim().length < minReason && <span className="field-err num">{reason.trim().length}/{minReason}</span>}
          </div>
          <footer><button className="btn btn-secondary" onClick={() => setAsk(null)}>{S.back}</button><button className="btn btn-primary" disabled={reason.trim().length < minReason} onClick={() => void send(ask, reason.trim())}>{S.sendAnswer}</button></footer>
        </div></div>
      )}
      {change && (
        <div className="scrim"><div className="modal w440" role="dialog" aria-label="Change your answer?">
          <header><h2>Change your answer?</h2></header>
          <div className="body"><p>You answered “{answered[p.ref]}” for {p.ref}. The recruiter sees the new answer; the first one stays in the history.</p></div>
          <footer><button className="btn btn-secondary" onClick={() => setChange(null)}>{S.cancel}</button>
            <button className="btn btn-primary" onClick={() => { const a = change; if (reasonMin(a) > 0) { setChange(null); setAsk(a); } else void send(a, '', true); }}>Change answer</button></footer>
        </div></div>
      )}
      {footer && <div className="muted" style={{ textAlign: 'center', padding: 'var(--prg-space-3)' }}>{footer}</div>}
      <div className="guest-bar">
        <span className="muted">{err ? <span className="field-err">{err}</span> : doneCount >= g.profiles.length ? S.guestAllDoneTo(g.profiles.length, unit) : doneCount > 0 ? <span className="num">{doneCount}/{g.profiles.length} answered · Next: {g.profiles.find((x) => !answered[x.ref])?.ref}</span> : S.guestScope}</span>
        <div className="row">
          {actions.slice(0, 3).map((a, i) => {
            const cls = i === 0 ? 'btn-primary' : i === 2 ? 'btn-ghost' : 'btn-secondary';
            return <button key={a} className={`btn ${cls}`} disabled={!!p.held}
              onClick={() => (answered[p.ref] ? setChange(a) : reasonMin(a) > 0 ? setAsk(a) : void send(a, ''))}>{a}</button>;
          })}
        </div>
      </div>
    </div>
  );
}
