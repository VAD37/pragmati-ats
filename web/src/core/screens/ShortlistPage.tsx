import { Link } from 'react-router-dom';
import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { absUrl, countdown, isKw } from '../util';
import type { Shortlist } from '../types';
import { BandBadge, ErrorState } from '../components/ui';
import { CheckBanner, SECOND_ROLES, SecondPassChip } from './SecondCheck';
import { useApp } from '../state';

export const LAST_SHORTLIST = 'ats_last_shortlist';
const LINK_URLS = 'ats_link_urls';
/** The API returns a link's token once (only its hash is stored), so the browser keeps the URL from the create response. */
export function rememberLink(id: string | number, url: string) {
  try { const m = JSON.parse(localStorage.getItem(LINK_URLS) ?? '{}'); m[String(id)] = url; localStorage.setItem(LINK_URLS, JSON.stringify(m)); } catch { /* ignore */ }
}
const knownLink = (id: string | number): string | null => { try { return JSON.parse(localStorage.getItem(LINK_URLS) ?? '{}')[String(id)] ?? null; } catch { return null; } };

export function ShortlistPage() {
  const { toast, term, session } = useApp();
  const [sl, setSl] = useState<Shortlist | null>(null);
  const [err, setErr] = useState(false);
  const id = localStorage.getItem(LAST_SHORTLIST);
  const load = useCallback(() => { if (id) api.shortlist(id).then(setSl).catch(() => setErr(true)); }, [id]);
  useEffect(load, [load]);
  const pending = sl?.check?.status === 'pending';
  useEffect(() => { if (!pending) return; const t = setTimeout(load, 1000); return () => clearTimeout(t); }, [pending, sl, load]);
  if (!id) return <div className="page"><div className="empty"><span>Nobody shortlisted yet. Tick people on a ranked list.</span><Link className="btn btn-primary" to="/">Open ranked list</Link></div></div>;
  if (err) return <div className="page"><ErrorState what="Could not load the shortlist" onRetry={() => { setErr(false); load(); }} /></div>;
  if (!sl) return <div className="page muted">Loading</div>;
  return (
    <div className="page stack">
      <h1>{term('nav_3', 'Shortlists')}</h1>
      {localStorage.getItem('ats_kw_notice') && <div className="banner banner-info" role="status">{localStorage.getItem('ats_kw_notice')}<button className="btn btn-ghost btn-sm" style={{ marginLeft: 'auto' }} onClick={() => { localStorage.removeItem('ats_kw_notice'); setSl({ ...sl }); }}>Dismiss</button></div>}
      {sl.check && <CheckBanner sid={sl.id} check={sl.check} items={sl.items} canWrite={SECOND_ROLES.includes(session.role)} onChanged={load} />}
      <div className="card stack">
        <h2>Candidates</h2>
        {sl.items.map((r) => <div key={r.cv_id} className="row"><span className="grow">{r.display_name}</span><BandBadge band={r.band} score={r.score} keyword={isKw(r)} /><SecondPassChip sp={r.second_pass} />{r.held && <span className="badge badge-lock" title={r.held_reason ?? ''}>Held back: privacy check failed, not shown to the client</span>}<span className={`badge ${r.answer ? 'badge-info' : ''}`} title={r.answer?.reason ?? ''}>{r.answer?.action ?? 'Waiting'}</span></div>)}
      </div>
      <div className="card stack">
        <h2>Links</h2>
        {!sl.links?.length && <span className="muted">No links yet.</span>}
        {sl.links?.map((l) => (
          <div key={l.id} className="row">
            <span className="mono grow">{l.url || knownLink(l.id) ? absUrl((l.url || knownLink(l.id)) as string) : 'Link issued. The URL was shown once when it was created.'}</span>
            <span className={`badge ${l.status === 'active' ? 'badge-ok' : 'badge-lock'}`}>{l.status === 'active' ? 'Active' : l.status === 'revoked' ? 'Revoked' : 'Expired'}</span>
            <span className="num muted">{countdown(l.expires_at)}</span>
            {l.status === 'active' && <button className="btn btn-secondary btn-sm" onClick={() => api.revokeLink(l.id).then(() => { toast('Link revoked'); load(); })}>Revoke link</button>}
          </div>
        ))}
      </div>
    </div>
  );
}
