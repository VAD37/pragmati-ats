import { useCallback, useEffect, useState } from 'react';
import { api, linkBlock, needsConfirm } from '../api';
import type { Link, Row, SendNotice, Shortlist } from '../types';
import { useApp } from '../state';
import { Modal } from '../components/ui';
import { absUrl, countdown, isKw } from '../util';
import { S, SECOND, roleLabel } from '../strings';
import { KeywordConfirm } from './KeywordConfirm';
import { LAST_SHORTLIST, rememberLink } from './ShortlistPage';
import { CheckBanner, SECOND_ROLES, uncheckedCount } from './SecondCheck';

const POLL_MS = 800;

/** Guest-ReviewTokenModal (560). */
export function ShortlistModal({ jobId, rows, onClose, confirmed = false, jobTitle = '' }: { jobId: string; rows: Row[]; onClose: (sent?: boolean) => void; confirmed?: boolean; jobTitle?: string }) {
  const { cfg, toast, term, session, setRole } = useApp();
  // The server refuses writes from a read-only viewer. Say so here; switch only when the person clicks.
  const readOnly = session.role === 'viewer';
  const sendRole = (session.roles.length ? session.roles : cfg.roles).find((r) => !(session.ops_roles ?? []).includes(r));
  const sendRoleLabel = sendRole ? (cfg.role_labels?.[sendRole] ?? roleLabel(sendRole)) : '';
  const alwaysBlind = cfg.guest.always_blind;
  const [hours, setHours] = useState<24 | 48 | 72>(72);
  const [blind, setBlind] = useState(false);
  const [include, setInclude] = useState<Record<string, boolean>>(() => Object.fromEntries(rows.map((r) => [r.cv_id, !r.flags.includes('pod_lock')])));
  const [link, setLink] = useState<Link | null>(null);
  const [notices, setNotices] = useState<SendNotice[]>([]);
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState<number | null>(null);
  const [ok, setOk] = useState(confirmed);
  const held = rows.filter((r) => r.flags.includes('pod_lock'));
  const failed = rows.filter((r) => r.flags.includes('assessment_failed'));
  const baseIds = rows.filter((r) => include[r.cv_id]).map((r) => r.cv_id);
  const key = baseIds.join(',');
  const [sl, setSl] = useState<Shortlist | null>(null);
  const [prepErr, setPrepErr] = useState(false);
  const [askUnchecked, setAskUnchecked] = useState<number | null>(null);
  const [okU, setOkU] = useState(false);
  const blindOn = alwaysBlind || blind;
  const check = sl?.check;
  const ids = sl ? sl.items.map((r) => r.cv_id) : baseIds;

  // The shortlist exists as soon as the modal opens, so the check can run and show before Send.
  useEffect(() => {
    setSl(null); setPrepErr(false);
    if (!baseIds.length || readOnly) return;
    let live = true;
    api.createShortlist(jobId, baseIds)
      .then(async (c) => { localStorage.setItem(LAST_SHORTLIST, c.id); const full = await api.shortlist(c.id); if (live) setSl(full); })
      .catch(() => live && setPrepErr(true));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, readOnly, jobId]);
  const refresh = useCallback(() => { if (sl) api.shortlist(sl.id).then(setSl).catch(() => undefined); }, [sl?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (check?.status !== 'pending') return; const t = setTimeout(refresh, POLL_MS); return () => clearTimeout(t); }, [check?.status, sl, refresh]);

  const create = async (conf = ok, unchecked = okU) => {
    if (!sl) return;
    setBusy(true);
    try {
      const l = await api.createLink(sl.id, hours, blindOn, conf, unchecked);
      const kwIds = rows.filter((r) => ids.includes(r.cv_id) && isKw(r)).map((r) => r.cv_id);
      if (kwIds.length) localStorage.setItem('ats_kw_sent', JSON.stringify({ job: jobId, jobTitle, ids: kwIds, at: Date.now() }));
      rememberLink(l.id, l.url || `/g/${l.token}`);
      setLink(l);
      setNotices(l.notices ?? []);
    } catch (e) {
      const lb = linkBlock(e);
      const nc = needsConfirm(e);
      if (lb?.needs_review) { if (lb.check) setSl({ ...sl, check: lb.check }); else refresh(); toast(SECOND.needReview, 'err'); }
      else if (lb?.pending) { refresh(); toast(SECOND.stillRunning); }
      else if (lb?.needs_confirm_unchecked) setAskUnchecked(lb.n ?? uncheckedCount(sl.items));
      else if (nc) setAsk(nc.keyword_only_count);
      else toast(SECOND.sendErr, 'err');
    }
    setBusy(false);
  };
  const url = link ? absUrl(link.url || `/g/${link.token}`) : '';
  const [copied, setCopied] = useState(false);
  const copy = () => { void navigator.clipboard?.writeText(url); setCopied(true); toast('Link copied'); };
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const revoke = async () => { if (link) { setConfirmRevoke(false); setLink(await api.revokeLink(link.id)); toast('Link revoked'); } };

  return (
    <Modal width={560} title={link ? 'Link ready' : term('shortlist_title', 'Send {n} shortlisted').replace('{n}', String(ids.length))} onClose={() => onClose(!!link)}
      footer={link
        ? <button className="btn btn-primary" onClick={() => onClose(true)}>{S.done}</button>
        : <><button className="btn btn-secondary" onClick={() => onClose(false)}>{S.cancel}</button><button className="btn btn-primary" disabled={busy || !sl || !ids.length || readOnly || check?.status === 'failed' || check?.status === 'pending'} onClick={() => (check?.status === 'unavailable' ? setAskUnchecked(uncheckedCount(sl?.items ?? [])) : void create())}>{term('create_link', S.createLink)}</button></>}>
      {!link ? (
        <>
          {readOnly && (
            <div className="missing" role="alert">{S.viewerCantSend}
              {sendRole && <button className="btn btn-secondary btn-sm" style={{ marginLeft: 8 }} onClick={() => void setRole(sendRole).then(() => toast(`Role set to ${sendRoleLabel}`)).catch(() => toast('Could not change role', 'err'))}>{S.viewerSwitch(sendRoleLabel)}</button>}
            </div>
          )}
          {prepErr && <div className="missing" role="alert">{SECOND.sendErr}</div>}
          {sl && check && <CheckBanner sid={sl.id} check={check} items={sl.items} canWrite={SECOND_ROLES.includes(session.role)} onChanged={refresh} />}
          {held.length > 0 && (
            <div className="missing" role="note">
              {held.map((h) => (
                <div key={h.cv_id}>{h.display_name} is interviewing in another pod. Left off this link.
                  <label className="row" style={{ marginTop: 4 }}><input type="checkbox" checked={!!include[h.cv_id]} onChange={(e) => setInclude({ ...include, [h.cv_id]: e.target.checked })} /> Include anyway</label>
                </div>
              ))}
            </div>
          )}
          {failed.length > 0 && (
            <div className="missing" role="note">{failed.map((f) => <div key={f.cv_id}>{f.display_name} failed the coding assessment. Untick to leave off.</div>)}</div>
          )}
          <div>
            <span className="field-label">Link expires after</span>
            <div className="row" role="radiogroup" aria-label="Expiry">
              {([24, 48, 72] as const).map((h) => <button key={h} role="radio" aria-checked={hours === h} aria-pressed={hours === h} className="chip" onClick={() => setHours(h)}>{h}h{h === 72 ? ' (default)' : ''}</button>)}
            </div>
          </div>
          {alwaysBlind
            ? <span className="badge badge-redacted">Blind profile · always on</span>
            : <label className="row"><input type="checkbox" checked={blind} onChange={(e) => setBlind(e.target.checked)} /><span>Also hide employers and profile links</span></label>}
          <div className="card" style={{ padding: 'var(--prg-space-3)' }}>
            <span className="field-label">Hidden before the link exists</span>
            <ul className="check-list">
              <li>Legal name</li><li>National ID</li><li>Phone and email</li><li>Compensation</li>
              {blindOn && <><li>GitHub and LinkedIn links</li><li>Past employers, shown as aliases</li><li>Header and footer text</li><li>PDF metadata</li></>}
            </ul>
          </div>
        </>
      ) : (
        <>
          {link.status === 'active' && (
            <div className="link-bar">
              <textarea className="input" readOnly rows={2} value={url} aria-label="Guest link" style={{ resize: 'none', wordBreak: 'break-all' }} onFocus={(e) => e.currentTarget.select()} />
              <button className="btn btn-secondary" onClick={copy}>{copied ? 'Copied ✓' : S.copyLink}</button>
            </div>
          )}
          <div className="row">
            <span className={`badge ${link.status === 'active' ? 'badge-ok' : 'badge-lock'}`}>{link.status === 'active' ? 'Active' : link.status === 'revoked' ? 'Revoked' : 'Expired'}</span>
            {link.status === 'active' && <span className="num muted">Expires in {countdown(link.expires_at)}</span>}
            {link.blind && <span className="badge badge-redacted">Identity hidden</span>}
            <span className="grow" />
            {link.status === 'active' && (confirmRevoke
              ? <><span className="muted">Revoke for everyone?</span><button className="btn btn-danger btn-sm" onClick={revoke}>Yes, revoke</button><button className="btn btn-ghost btn-sm" onClick={() => setConfirmRevoke(false)}>{S.cancel}</button></>
              : <button className="btn btn-ghost btn-sm" onClick={() => setConfirmRevoke(true)}>{S.revokeLink}</button>)}
          </div>
          {notices.map((n) => (
            <div key={n.kind} className="banner banner-warn" role="status">
              {n.kind === 'sync_locked'
                ? `${term('downstream_sync', 'The downstream system')} is locked for ${n.window_hours ?? 48} h. Hires are held and retried.`
                : n.kind === 'budget'
                  ? `${term('position_budget', 'Budget')}: ${n.reason ?? 'no free slot for this role'}.`
                  : String(n.kind)}
            </div>
          ))}
          <span className="muted">No login needed. Every open is logged.</span>
        </>
      )}
      {askUnchecked !== null && (
        <Modal title={SECOND.uncheckedTitle} onClose={() => setAskUnchecked(null)}
          footer={<><button className="btn btn-secondary" onClick={() => setAskUnchecked(null)}>{SECOND.uncheckedWait}</button><button className="btn btn-primary" onClick={() => { setAskUnchecked(null); setOkU(true); void create(ok, true); }}>{SECOND.uncheckedSend}</button></>}>
          <p>{SECOND.uncheckedBody(askUnchecked)}</p>
        </Modal>
      )}
      {ask !== null && <KeywordConfirm k={ask} n={ids.length} onWait={() => { setAsk(null); onClose(false); }} onSend={() => { setAsk(null); setOk(true); void create(true); }} />}
    </Modal>
  );
}
