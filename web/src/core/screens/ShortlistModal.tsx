import { useState } from 'react';
import { api, needsConfirm } from '../api';
import type { Link, Row, SendNotice } from '../types';
import { useApp } from '../state';
import { Modal } from '../components/ui';
import { absUrl, countdown, isKw } from '../util';
import { S, roleLabel } from '../strings';
import { KeywordConfirm } from './KeywordConfirm';
import { LAST_SHORTLIST, rememberLink } from './ShortlistPage';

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
  const ids = rows.filter((r) => include[r.cv_id]).map((r) => r.cv_id);
  const blindOn = alwaysBlind || blind;

  const create = async (conf = ok) => {
    setBusy(true);
    try {
      const sl = await api.createShortlist(jobId, ids);
      localStorage.setItem(LAST_SHORTLIST, sl.id);
      const l = await api.createLink(sl.id, hours, blindOn, conf);
      const kwIds = rows.filter((r) => include[r.cv_id] && isKw(r)).map((r) => r.cv_id);
      if (kwIds.length) localStorage.setItem('ats_kw_sent', JSON.stringify({ job: jobId, jobTitle, ids: kwIds, at: Date.now() }));
      rememberLink(l.id, l.url || `/g/${l.token}`);
      setLink(l);
      setNotices(l.notices ?? []);
    } catch (e) {
      const nc = needsConfirm(e);
      if (nc) setAsk(nc.keyword_only_count);
      else toast('Could not create the link. Nothing was sent.', 'err');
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
        : <><button className="btn btn-secondary" onClick={() => onClose(false)}>{S.cancel}</button><button className="btn btn-primary" disabled={busy || !ids.length || readOnly} onClick={() => void create()}>{term('create_link', S.createLink)}</button></>}>
      {!link ? (
        <>
          {readOnly && (
            <div className="missing" role="alert">{S.viewerCantSend}
              {sendRole && <button className="btn btn-secondary btn-sm" style={{ marginLeft: 8 }} onClick={() => void setRole(sendRole).then(() => toast(`Role set to ${sendRoleLabel}`)).catch(() => toast('Could not change role', 'err'))}>{S.viewerSwitch(sendRoleLabel)}</button>}
            </div>
          )}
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
      {ask !== null && <KeywordConfirm k={ask} n={ids.length} onWait={() => { setAsk(null); onClose(false); }} onSend={() => { setAsk(null); setOk(true); void create(true); }} />}
    </Modal>
  );
}
