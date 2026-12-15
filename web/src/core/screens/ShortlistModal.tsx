// Send modal (contract C7 as amended by H1, H12, I5, K1, K4, Q1, T4): who gets it, what is masked, expiry, scope. One primary: Send link.
import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { api, linkBlock, needsConfirm } from '../api';
import { flow } from '../api.flow';
import type { Row, SendNotice } from '../types';
import type { FlowLink, FlowShortlist, Position, Reviewer } from '../types.flow';
import { useApp } from '../state';
import { Button, ErrorState, Icon, Modal, Skeleton, Tag } from '../components/ui';
import { guideDone, setGuideGuestUrl } from '../components/Guide';
import { absUrl, fmtTime, isKw } from '../util';
import { S } from '../strings';
import { EV_DS } from '../strings/evidence';
import { KeywordConfirm } from './KeywordConfirm';
import { LinkActions, deliveryWord, rememberLink } from './ShortlistPage';
import { CheckBanner, SECOND_ROLES, uncheckedCount } from './SecondCheck';
import { MailPreviewPanel } from './mail/EmailView';
import { MAIL } from '../strings/mail';
import { HIRE } from '../strings/hire';
import '../styles/evidence.css';

const POLL_MS = 800;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** DS Guest-ReviewTokenModal (560). `shortlistId` reuses a shortlist that already exists (Shortlists › Not sent). */
export function ShortlistModal({ jobId, rows, onClose, confirmed = false, jobTitle = '', onUntick, shortlistId }: {
  jobId: string; rows: Row[]; onClose: (sent?: boolean) => void; confirmed?: boolean; jobTitle?: string; onUntick?: (cvId: string) => void; shortlistId?: string;
}) {
  const { cfg, toast, term, session } = useApp();
  const viewer = session.role === 'viewer';
  const alwaysBlind = cfg.guest.always_blind;
  const [gone, setGone] = useState<string[]>([]);
  const people = rows.filter((r) => !gone.includes(r.cv_id));
  const [to, setTo] = useState<Reviewer[]>(() => (cfg.guest.reviewers ?? []).map((r) => ({ ...r })));
  const [hours, setHours] = useState<24 | 48 | 72>(72);
  const [editing, setEditing] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [blind, setBlind] = useState(alwaysBlind);
  const [sl, setSl] = useState<FlowShortlist | null>(null);
  const [prepErr, setPrepErr] = useState(false);
  const [position, setPosition] = useState<Position | null>(null);
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState<number | null>(null);
  const [links, setLinks] = useState<FlowLink[] | null>(null);
  const [urls, setUrls] = useState<Record<string, string>>({});
  const [notices, setNotices] = useState<SendNotice[]>([]);
  const [stripped, setStripped] = useState<number | null>(null);
  const check = sl?.check;
  const n = people.length;

  // The shortlist exists as soon as the modal opens, so its checks run before Send.
  const prepare = useCallback(() => {
    setPrepErr(false);
    if (viewer || !rows.length) return;
    let live = true;
    (shortlistId ? Promise.resolve(shortlistId) : api.createShortlist(jobId, rows.map((r) => r.cv_id)).then((c) => c.id))
      .then((id) => flow.shortlist(id)).then((full) => { if (live) setSl(full); }).catch(() => live && setPrepErr(true));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, shortlistId, viewer]);
  useEffect(() => prepare(), [prepare]);
  useEffect(() => { flow.job(jobId).then((j) => setPosition(j.position ?? null)).catch(() => undefined); }, [jobId]);
  const refresh = useCallback(() => { if (sl) flow.shortlist(sl.id).then(setSl).catch(() => undefined); }, [sl?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (check?.status !== 'pending' || links) return; const t = setTimeout(refresh, POLL_MS); return () => clearTimeout(t); }, [check?.status, sl, links, refresh]);

  const untick = (cv: string) => {
    setGone((g) => [...g, cv]); onUntick?.(cv);
    if (sl) void api.removeFromShortlist(sl.id, cv).then(refresh).catch(() => undefined);
    if (n <= 1) onClose(false);
  };

  const send = async (confirmKw = confirmed) => {
    if (!sl) return;
    setBusy(true);
    try {
      const r = await flow.send(sl.id, { expiry_hours: hours, blind: alwaysBlind || blind, recipients: to, ...(confirmKw ? { confirm_keyword_only: true } : {}), ...(check?.status === 'unavailable' ? { confirm_unchecked: true } : {}) });
      const known: Record<string, string> = {};
      r.links.forEach((l) => { const u = l.url || (l.token ? `/g/${l.token}` : ''); if (u) { known[String(l.id)] = absUrl(u); rememberLink(l.id, u); } });
      const kwIds = people.filter((p) => isKw(p)).map((p) => p.cv_id);
      if (kwIds.length) localStorage.setItem('ats_kw_sent', JSON.stringify({ job: jobId, jobTitle, ids: kwIds, at: Date.now() }));
      setUrls(known); setLinks(r.links); setNotices(r.notices ?? []);
      const newest = r.links[r.links.length - 1];
      guideDone('send');
      if (newest && known[String(newest.id)]) setGuideGuestUrl(known[String(newest.id)]);
      if (r.links.some((l) => l.blind)) {
        void Promise.all(people.map((p) => api.evidence(p.cv_id, jobId))).then((evs) => setStripped(evs.reduce((a, e) => a + Object.values(e.pii_counts).reduce((x, y) => x + y, 0), 0))).catch(() => undefined);
      }
    } catch (e) {
      const lb = linkBlock(e);
      const nc = needsConfirm(e);
      if (lb?.needs_review) { if (lb.check) setSl({ ...sl, check: lb.check }); else refresh(); }
      else if (lb?.pending) refresh();
      else if (nc) setAsk(nc.keyword_only_count);
      else { const st = (e as { status?: number } | null)?.status; const locked = st === 409 && /"reason":\s*"locked"/.test(String((e as Error | null)?.message ?? '')); toast(locked ? S.sendLocked : st === 503 ? S.mailOff : st === 400 ? S.badRecipients : S.linkErr, 'err'); if (locked) refresh(); }
    }
    setBusy(false);
  };
  const copy = (l: FlowLink) => { void navigator.clipboard?.writeText(urls[String(l.id)]); toast(S.linkCopied); };
  const revoke = async (l: FlowLink) => {
    try { const r = await flow.revoke(l.id); setLinks((cur) => (cur ?? []).map((x) => (x.id === l.id ? { ...x, status: r?.status ?? 'revoked' } : x))); toast(S.linkRevoked); }
    catch { toast(S.saveFailed, 'err'); }
  };

  const sendWord = term('send_shortlist', 'Send to Risk');
  const flagged = check?.status === 'failed' ? [...new Map(check.reasons.map((r) => [r.cv_id, r])).values()] : [];
  const held = (sl?.items ?? []).some((i) => i.held);

  // Facts, only when true.
  const facts: { text: string; ok?: boolean; title?: string }[] = [];
  const unchecked = uncheckedCount(sl?.items ?? []);
  if (unchecked > 0) facts.push({ text: S.evNotChecked(unchecked) });
  people.filter((p) => p.flags.includes('assessment_failed')).forEach((p) => facts.push({ text: S.codilityFail(p.display_name) }));
  people.filter((p) => p.flags.includes('pod_lock')).forEach((p) => facts.push({ text: S.softLocked(p.display_name), title: p.lock?.message }));
  const kwN = people.filter((p) => isKw(p)).length;
  if (kwN > 0) facts.push({ text: S.kwOnly(kwN) });
  if (position) facts.push(position.free > 0 ? { text: S.evPositionFree(position.free), ok: true } : { text: S.noPosition }); // shown here only, where sending uses it
  // After sending: one flat list, same shape on both tenants. Expiry first, then the tenant's own facts.
  const after: { text: string; title?: string; ds?: string; tone?: 'ok' | 'bad' | 'plain' }[] = [{ text: S.expiresIn(hours), tone: 'plain' }];
  notices.forEach((x) => {
    if (x.kind === 'sync_locked') after.push({ text: S.payrollHeld(x.window_hours ?? 48), title: EV_DS.payrollLock });
    else if (x.kind === 'budget' && !position) after.push({ text: S.noPosition });
  });

  if (links && held) after.push({ text: EV_DS.scanFail, ds: 'scan', tone: 'bad' });
  else if (links && stripped !== null && links.some((l) => l.blind)) after.push({ text: EV_DS.scanPass(stripped), ds: 'scan', tone: 'ok', title: S.evTipScan });

  // The sheet opens as a summary (names, recipients, expiry, scope) with one Edit; a missing or bad address opens the fields.
  useEffect(() => { if (to.length > 0 && !to.every((r) => EMAIL.test(r.email.trim()))) setEditing(true); }, [to]);
  const emailsOk = to.length > 0 && to.every((r) => EMAIL.test(r.email.trim()));
  const title = links ? S.sendTitle(S.sent, links.length) : flagged.length ? S.blockedTitle(flagged.length) : S.sendTitle(sendWord, n);

  if (flagged.length && !links) {
    return (
      <Modal width={560} title={title} onClose={() => onClose(false)}
        footer={<><Button onClick={() => onClose(false)}>{S.cancel}</Button><RouterLink className="btn btn-primary" data-primary="" data-testid="primary-action" to={`/jobs/${jobId}?flagged=1`} onClick={() => onClose(false)}><Icon name="flag" />{S.openFlagged(flagged.length)}</RouterLink></>}>
        <ul className="sm-names" data-testid="send-blocked">
          {flagged.map((r) => (
            <li key={r.cv_id} className="sm-name sm-name-warn" title={r.label}>
              <Icon name="flag" size={12} /><RouterLink data-quote to={`/jobs/${jobId}?flagged=1`} onClick={() => onClose(false)}>{r.display_name}</RouterLink>
              {!viewer && <Button variant="icon" size="sm" icon="x" title={S.removeName(r.display_name)} onClick={() => untick(r.cv_id)} />}
            </li>
          ))}
        </ul>
      </Modal>
    );
  }

  return (
    <Modal width={560} title={title} onClose={() => onClose(!!links)}
      footer={links
        ? <Button variant="primary" data-primary="" onClick={() => onClose(true)}>{S.done}</Button>
        : <>
          <Button onClick={() => onClose(false)}>{S.cancel}</Button>
          {viewer && <Tag>{S.evViewOnly}</Tag>}
          <Button variant="primary" icon="send" data-primary="" busy={busy} disabled={viewer || !sl || !n || !emailsOk || check?.status === 'pending'} onClick={() => void send()}>{S.sendLink}</Button>
        </>}>
      {links ? (
        <>
          <ul className="sm-sent">
            {links.map((l) => {
              const live = l.status === 'active'; const url = urls[String(l.id)];
              return (
                <li key={l.id} className={live ? '' : 'off'} title={S.demoMail} data-testid="sent-line">
                  <div className="sm-sent-row" data-testid="row">
                    <span className="sm-sent-who">
                      <Icon name={live ? 'check' : 'x'} size={14} />
                      <span className="ev-dots"><strong data-quote>{l.audience}</strong>{l.email && <span data-quote>{l.email}</span>}</span>
                    </span>
                    <span className="ev-dots sm-sent-meta">
                      <span>{deliveryWord(l)}</span>
                      <time data-quote className="num" {...fmtTime(l.delivery?.at ?? new Date().toISOString())} />
                    </span>
                    <span className="grow" />
                    {live && url && !held && <LinkActions url={url} onCopy={() => copy(l)} onRevoke={() => void revoke(l)} />}
                  </div>
                </li>
              );
            })}
          </ul>
          <ul className="sm-facts">{after.map((f) => <li key={f.text} title={f.title} data-ds={f.ds} className={f.tone}>{f.text}</li>)}</ul>
          {/* contract T4: where the answers land */}
          <div className="sm-answers" data-testid="answers-in">{HIRE.answersIn} <RouterLink to={`/shortlist?job=${encodeURIComponent(jobId)}`} onClick={() => onClose(true)}>{term('nav_3', S.navLinks)}</RouterLink></div>
        </>
      ) : prepErr ? (
        <ErrorState title={S.linkErr} onRetry={() => { prepare(); }} />
      ) : (
        <>
          <ul className="sm-names" aria-label={sendWord}>
            {people.map((p) => (
              <li key={p.cv_id} className="sm-name"><span data-quote>{p.display_name}</span><Button variant="icon" size="sm" icon="x" title={S.removeName(p.display_name)} onClick={() => untick(p.cv_id)} /></li>
            ))}
          </ul>
          {!viewer && !sl && <Skeleton rows={2} />}
          {sl && check?.status === 'pending' && <CheckBanner sid={sl.id} check={check} items={sl.items} canWrite={SECOND_ROLES.includes(session.role)} onChanged={refresh} />}
          <div className="field">
            <div className="sm-to-head">
              <span className="field-label">{S.sendTo}</span>
              <span className="grow" />
              {sl && !viewer && to.length > 0 && <Button size="sm" icon="eye" aria-expanded={previewing} onClick={() => setPreviewing(!previewing)}>{previewing ? MAIL.hidePreview : MAIL.preview}</Button>}
              {!editing && !viewer && <Button size="sm" icon="sliders" onClick={() => setEditing(true)}>{S.evEdit}</Button>}
            </div>
            <div className="sm-to">
              {to.map((r, i) => (
                <label key={r.audience} style={{ display: 'contents' }}>
                  <span data-quote>{r.audience}</span>
                  {editing
                    ? <input className="input" type="email" value={r.email} aria-label={S.emailFor(r.audience)} aria-invalid={!EMAIL.test(r.email.trim())} onChange={(e) => setTo(to.map((x, j) => (j === i ? { ...x, email: e.target.value } : x)))} />
                    : <strong className="sm-mail" data-quote>{r.email}</strong>}
                </label>
              ))}
            </div>
            {previewing && sl && <MailPreviewPanel sid={sl.id} to={to} blind={alwaysBlind || blind} hours={hours} />}
          </div>
          <div className="sm-grid">
            <span className="field-label">{S.expires}</span>
            {editing ? (
              <select className="select" aria-label={S.expires} value={hours} onChange={(e) => setHours(Number(e.target.value) as 24 | 48 | 72)}>
                {([24, 48, 72] as const).map((h) => <option key={h} value={h}>{h}h</option>)}
              </select>
            ) : <span className="num" data-quote>{hours}h</span>}
            {editing && !alwaysBlind && <span className="field-label">{S.scope}</span>}
            {editing && !alwaysBlind && (
              <select className="select" aria-label={S.scope} data-ds="scope" value={blind ? 'shortlist' : 'single'} onChange={(e) => setBlind(e.target.value === 'shortlist')}>
                <option value="single">{EV_DS.scopeSingle}</option>
                <option value="shortlist">{EV_DS.scopeShortlist}</option>
              </select>
            )}
            <span className="field-label">{S.masked}</span>
            {/* One plain line; the design-system literals (scope and each hidden field) live in its title. */}
            <span data-ds="masked" title={[alwaysBlind || blind ? EV_DS.scopeShortlist : EV_DS.scopeSingle, ...(alwaysBlind || blind ? EV_DS.maskedBlind : EV_DS.maskedPacket)].join(' · ')}>{alwaysBlind || blind ? S.hiddenBlind : S.hiddenPacket}</span>
          </div>
          {facts.length > 0 && <ul className="sm-facts">{facts.map((f) => <li key={f.text} className={f.ok ? 'ok' : ''} title={f.title}>{f.text}</li>)}</ul>}
        </>
      )}
      {ask !== null && <KeywordConfirm k={ask} n={n} onWait={() => { setAsk(null); onClose(false); }} onSend={() => { setAsk(null); void send(true); }} />}
    </Modal>
  );
}
