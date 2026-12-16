// Send modal (contract C7 as amended by H1, H12, I5, K1, K4, Q1, T4): who gets it, what is masked, expiry, scope. One primary: Send link.
import { useCallback, useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { api, linkBlock, needsConfirm } from '../api';
import { flow } from '../api.flow';
import type { Row, SendNotice, ShortlistCheck } from '../types';
import type { FlowLink, FlowShortlist, Position, Reviewer } from '../types.flow';
import { useApp } from '../state';
import { Button, ErrorState, Icon, Modal, Skeleton, Tag, WhyBox } from '../components/ui';
import { guideDone, setGuideGuestUrl, useGuideState } from '../components/Guide';
import { absUrl, fmtTime, isKw } from '../util';
import { poll } from '../poll';
import { forgetLink, liveReviewLink, rememberLink } from '../reviewLinks';
import { S } from '../strings';
import { EV_DS } from '../strings/evidence';
import { KeywordConfirm } from './KeywordConfirm';
import { LinkActions, deliveryWord } from './ShortlistPage';
import { MailPreviewPanel, ViewEmail } from './mail/EmailView';
import { MAIL } from '../strings/mail';
import { guideSteps } from '../strings/guide';
import { HIRE } from '../strings/hire';
import '../styles/evidence.css';

const POLL_MS = 800;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** DS Guest-ReviewTokenModal (560). `shortlistId` reuses a shortlist that already exists (Shortlists › Not sent). */
export function ShortlistModal({ jobId, rows, onClose, confirmed = false, jobTitle = '', onUntick, shortlistId, rationales = {} }: {
  jobId: string; rows: Row[]; onClose: (sent?: boolean) => void; confirmed?: boolean; jobTitle?: string; onUntick?: (cvId: string) => void; shortlistId?: string; rationales?: Record<string, string>;
}) {
  const { cfg, toast, term, session } = useApp();
  const delivery = session.pilot ? MAIL.manual : MAIL.demo;
  const guide = useGuideState();
  const viewer = session.role === 'viewer';
  const alwaysBlind = cfg.guest.always_blind;
  const [to, setTo] = useState<Reviewer[]>(() => (cfg.guest.reviewers ?? []).map((r) => ({ ...r })));
  const [hours, setHours] = useState<24 | 48 | 72>(72);
  const [editing, setEditing] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [blind, setBlind] = useState(alwaysBlind);
  const [sl, setSl] = useState<FlowShortlist | null>(null);
  const people = sl?.items ?? rows;
  const [draftReasons, setDraftReasons] = useState<Record<string, string>>({});
  const needsReason = (sl?.items ?? []).filter((p) => !p.rationale && ['C', 'D'].includes(p.overridden_band ?? p.band));
  const missingReason = needsReason.some((p) => Array.from((draftReasons[p.cv_id] ?? '').trim()).length < 20);
  const [prepErr, setPrepErr] = useState(false);
  const [position, setPosition] = useState<Position | null>(null);
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState<{ count: number; unchecked: ShortlistCheck | null } | null>(null);
  const [uncheckedAsk, setUncheckedAsk] = useState<ShortlistCheck | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [blockedIds, setBlockedIds] = useState<string[]>([]);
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
    (shortlistId ? Promise.resolve(shortlistId) : api.createShortlist(jobId, rows.map((r) => r.cv_id), rationales).then((c) => c.id))
      .then((id) => flow.shortlist(id)).then((full) => { if (live) setSl(full); }).catch(() => live && setPrepErr(true));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, shortlistId, viewer]);
  useEffect(() => prepare(), [prepare]);
  useEffect(() => { flow.job(jobId).then((j) => setPosition(j.position ?? null)).catch(() => undefined); }, [jobId]);
  const sid = sl?.id;
  useEffect(() => {
    if (!sid || check?.status !== 'pending' || links || removing) return;
    let active = true;
    const stop = poll(async () => { const view = await flow.shortlist(sid); if (active) setSl(view); }, POLL_MS);
    return () => { active = false; stop(); };
  }, [sid, check?.status, links, removing]);

  const remove = async (cv: string) => {
    if (!sl || busy || removing) return;
    setRemoving(String(cv));
    try {
      const next = await api.removeFromShortlist(sl.id, cv).catch(async () => {
        const latest = await flow.shortlist(sl.id);
        if (latest.items.some((item) => String(item.cv_id) === String(cv))) return null;
        return latest; // The server may have applied the removal before the response was lost.
      });
      if (!next) { toast(S.removeFailed, 'err'); return; }
      setSl(next);
      setBlockedIds((ids) => ids.filter((id) => id !== String(cv)));
      setUncheckedAsk(null);
      setAsk(null);
      onUntick?.(cv);
      if (!next.items.length) onClose(false);
    } catch { toast(S.removeFailed, 'err'); }
    finally { setRemoving(null); }
  };

  const send = async (confirmKw = confirmed, unchecked: ShortlistCheck | null = null) => {
    if (!sl || busy || removing || missingReason) return;
    if (check?.status === 'unavailable' && !unchecked) { setUncheckedAsk(check); return; }
    setBusy(true);
    try {
      const consent = unchecked ? { confirm_unchecked: true, unchecked_reasons: Object.fromEntries(unchecked.reasons.map((r) => [String(r.cv_id), r.kind])) } : {};
      const r = await flow.send(sl.id, { expiry_hours: hours, blind: alwaysBlind || blind, recipients: to,
        rationales: Object.fromEntries(needsReason.map((p) => [p.cv_id, draftReasons[p.cv_id].trim()])),
        ...(confirmKw ? { confirm_keyword_only: true } : {}), ...consent });
      const known: Record<string, string> = {};
      r.links.forEach((l) => { const u = l.url || (l.token ? `/g/${l.token}` : ''); if (u && !held) { known[String(l.id)] = absUrl(u); rememberLink(l, u); } });
      setUrls(known); setLinks(r.links); setNotices(r.notices ?? []);
      try {
        const kwIds = people.filter((p) => isKw(p)).map((p) => p.cv_id);
        if (kwIds.length) localStorage.setItem('ats_kw_sent', JSON.stringify({ job: jobId, jobTitle, ids: kwIds, at: Date.now() }));
        if (!session.pilot) {
          const newest = r.links[r.links.length - 1];
          guideDone('send');
          if (newest && known[String(newest.id)]) setGuideGuestUrl(known[String(newest.id)]);
        }
      } catch { /* Link creation succeeded even if this browser cannot keep the guide or rescore notice. */ }
      if (r.links.some((l) => l.blind)) {
        void Promise.all(people.map((p) => api.evidence(p.cv_id, jobId))).then((evs) => setStripped(evs.reduce((a, e) => a + Object.values(e.pii_counts).reduce((x, y) => x + y, 0), 0))).catch(() => undefined);
      }
    } catch (e) {
      const lb = linkBlock(e);
      const nc = needsConfirm(e);
      if (lb?.reason === 'rationale_required') {
        try { setSl(await flow.shortlist(sl.id)); } catch { toast(S.linkErr, 'err'); }
      } else if (lb?.reason === 'locked') { setBlockedIds((lb.cv_ids ?? []).map(String)); toast(S.sendLocked, 'err'); }
      else if (lb?.check) {
        setSl({ ...sl, check: lb.check });
        if (lb.needs_confirm_unchecked) setUncheckedAsk(lb.check);
      } else if (lb?.pending) setSl({ ...sl, check: { status: 'pending', reasons: [] } });
      else if (nc) setAsk({ count: nc.keyword_only_count, unchecked });
      else if (session.pilot && e instanceof Error && e.message.includes('Choose an assigned pilot reviewer')) toast(MAIL.assignmentChanged, 'err');
      else { const st = (e as { status?: number } | null)?.status; toast(st === 503 ? S.mailOff : st === 400 ? S.badRecipients : S.linkErr, 'err'); }
    }
    setBusy(false);
  };
  const copy = async (link: FlowLink) => {
    const url = urls[String(link.id)];
    if (!url || !liveReviewLink(link) || !navigator.clipboard) { toast(MAIL.copyFailed, 'err'); return; }
    try { await navigator.clipboard.writeText(url); toast(S.linkCopied); }
    catch { toast(MAIL.copyFailed, 'err'); }
  };
  const revoke = async (l: FlowLink) => {
    try { const r = await flow.revoke(l.id); forgetLink(l); setLinks((cur) => (cur ?? []).map((x) => (x.id === l.id ? { ...x, status: r?.status ?? 'revoked' } : x))); toast(S.linkRevoked); }
    catch { toast(S.saveFailed, 'err'); }
  };

  const sendWord = term('send_shortlist', 'Send to Risk');
  const flagged = check?.status === 'failed' ? [...new Map(check.reasons.map((r) => [r.cv_id, r])).values()] : [];
  const held = (alwaysBlind || blind) && (sl?.items ?? []).some((i) => i.held);
  const blocked = people.filter((p) => blockedIds.includes(String(p.cv_id)));

  // Facts, only when true.
  const facts: { text: string; ok?: boolean; title?: string }[] = [];
  if (check?.status === 'unavailable') facts.push({ text: S.evNotChecked(check.reasons.length) });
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
  const guideLink = links?.find((link) => urls[String(link.id)] === guide.guestUrl && liveReviewLink(link));
  const guided = !session.pilot && !held && !guide.closed && !guide.done.includes('answer') && guideLink;
  const guideLabel = guided ? guideSteps(cfg.tenant_mode).find((step) => step.key === 'answer')?.title : undefined;
  const addresses = to.map((r) => r.email.trim().toLowerCase());
  const repeated = (address: string) => !!address && addresses.indexOf(address) !== addresses.lastIndexOf(address);
  const duplicateEmails = addresses.some(repeated);
  const emailsOk = addresses.length > 0 && addresses.every((address) => EMAIL.test(address)) && !duplicateEmails;
  useEffect(() => { if (!emailsOk) setEditing(true); }, [emailsOk]);
  const title = links ? S.sendTitle(MAIL.linksReady, links.length) : flagged.length ? S.blockedTitle(flagged.length) : S.sendTitle(sendWord, n);

  if (flagged.length && !links) {
    return (
      <Modal width={560} title={title} onClose={() => onClose(false)} blocking={!!removing}
        footer={<Button disabled={!!removing} onClick={() => onClose(false)}>{S.cancel}</Button>}>
        <ul className="sm-names" data-testid="send-blocked">
          {flagged.map((r) => (
            <li key={r.cv_id} className="sm-name sm-name-warn" title={r.label}>
              <Icon name="flag" size={12} />{removing ? <span data-quote>{r.display_name}</span> : <RouterLink data-quote to={`/jobs/${jobId}?cv=${encodeURIComponent(r.cv_id)}`} onClick={() => onClose(false)}>{r.display_name}</RouterLink>}
              {!viewer && <Button size="sm" icon="x" aria-label={S.removeName(r.display_name)} disabled={!!removing} busy={removing === String(r.cv_id)} onClick={() => void remove(r.cv_id)}>{S.removeShortlist}</Button>}
            </li>
          ))}
        </ul>
      </Modal>
    );
  }

  return (
    <Modal width={560} title={title} onClose={() => onClose(!!links)} blocking={!!ask || !!uncheckedAsk || busy || !!removing}
      footer={links
        ? <Button variant={guideLabel ? undefined : 'primary'} data-primary={guideLabel ? undefined : ''} onClick={() => onClose(true)}>{S.done}</Button>
        : <>
          <Button disabled={busy || !!removing || !!ask || !!uncheckedAsk} onClick={() => onClose(false)}>{S.cancel}</Button>
          {viewer && <Tag>{S.evViewOnly}</Tag>}
          <Button variant="primary" icon="send" data-primary="" busy={busy} disabled={viewer || !sl || !n || missingReason || !emailsOk || !!removing || !!blocked.length || check?.status === 'pending'} onClick={() => void send()}>{MAIL.createLinks}</Button>
        </>}>
      {links ? (
        <>
          <ul className="sm-sent">
            {links.map((l) => {
              const live = liveReviewLink(l); const url = urls[String(l.id)];
              return (
                <li key={l.id} className={live ? '' : 'off'} title={session.pilot ? delivery : S.demoMail} data-testid="sent-line">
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
                    {live && url && !held && <LinkActions url={url} guideLabel={l === guideLink ? guideLabel : undefined} onCopy={() => void copy(l)} onRevoke={() => void revoke(l)} />}
                    {sl && <ViewEmail sid={sl.id} link={l} url={live && !held ? url ?? null : null} />}
                  </div>
                </li>
              );
            })}
          </ul>
          <span className="muted">{delivery}</span>
          <ul className="sm-facts">{after.map((f) => <li key={f.text} title={f.title} data-ds={f.ds} className={f.tone}>{f.text}</li>)}</ul>
          {/* contract T4: where the answers land */}
          <div className="sm-answers" data-testid="answers-in">{HIRE.answersIn} <RouterLink to={`/shortlist?job=${encodeURIComponent(jobId)}`} onClick={() => onClose(true)}>{term('nav_3', S.navLinks)}</RouterLink></div>
        </>
      ) : prepErr ? (
        <ErrorState title={S.linkErr} onRetry={() => { prepare(); }} />
      ) : (
        <>
          <ul className="sm-names" aria-label={sendWord}>
            {people.map((p) => {
              const cannotSend = blockedIds.includes(String(p.cv_id));
              return <li key={p.cv_id} className="sm-name"><span data-quote>{p.display_name}</span>
                {cannotSend && <Tag>{S.sendUnavailable}</Tag>}
                <Button variant={cannotSend ? undefined : 'icon'} size="sm" icon="x" aria-label={S.removeName(p.display_name)} title={S.removeShortlist} disabled={!sl || busy || !!removing} busy={removing === String(p.cv_id)} onClick={() => void remove(p.cv_id)}>{cannotSend ? S.removeShortlist : null}</Button>
              </li>;
            })}
          </ul>
          {!viewer && !sl && <Skeleton rows={2} />}
          {needsReason.map((p) => (
            <WhyBox key={p.cv_id} label={`${p.display_name} · ${S.evWhyLabel}`} rows={2}
              value={draftReasons[p.cv_id] ?? ''} onChange={(v) => setDraftReasons((prev) => ({ ...prev, [p.cv_id]: v }))} />
          ))}
          {check?.status === 'pending' && <div className="sc-line" role="status" data-testid="check-pending"><i className="spin" />{S.checkRunning}</div>}
          <div className="field">
            <div className="sm-to-head">
              <span className="field-label">{S.sendTo}</span>
              <span className="muted">{delivery}</span>
              <span className="grow" />
              {sl && !viewer && to.length > 0 && <Button size="sm" icon="eye" aria-expanded={previewing} onClick={() => setPreviewing(!previewing)}>{previewing ? MAIL.hidePreview : MAIL.preview}</Button>}
              {!editing && !viewer && <Button size="sm" icon="sliders" onClick={() => setEditing(true)}>{S.evEdit}</Button>}
            </div>
            <div className="sm-to">
              {to.map((r, i) => (
                <label key={r.audience} style={{ display: 'contents' }}>
                  <span data-quote>{r.audience}</span>
                  {editing && !session.pilot
                    ? <input className="input" type="email" value={r.email} aria-label={S.emailFor(r.audience)} aria-invalid={!EMAIL.test(addresses[i]) || repeated(addresses[i])} onChange={(e) => setTo(to.map((x, j) => (j === i ? { ...x, email: e.target.value } : x)))} />
                    : <strong className="sm-mail" data-quote>{r.email}</strong>}
                </label>
              ))}
            </div>
            {duplicateEmails && <span role="alert">{S.useDistinctEmails}</span>}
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
      {ask && <KeywordConfirm k={ask.count} n={n} onWait={() => { setAsk(null); onClose(false); }} onSend={() => { setAsk(null); void send(true, ask.unchecked); }} />}
      {uncheckedAsk && <Modal width={440} title={S.secondUnavailable} onClose={() => setUncheckedAsk(null)}
        footer={<><Button onClick={() => setUncheckedAsk(null)}>{S.uncheckedBack}</Button><Button variant="primary" data-primary="" onClick={() => { setUncheckedAsk(null); void send(confirmed, uncheckedAsk); }}>{S.uncheckedSend}</Button></>}>
        <ul className="facts-list" data-testid="unchecked-confirm">
          {uncheckedAsk.reasons.map((r) => <li key={r.cv_id}><strong data-quote>{r.display_name}</strong><div data-quote>{r.label}</div></li>)}
        </ul>
      </Modal>}
    </Modal>
  );
}
