import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { absUrl, countdown } from '../util';
import type { Shortlist } from '../types';
import { BandBadge, ErrorState } from '../components/ui';
import { useApp } from '../state';

export const LAST_SHORTLIST = 'ats_last_shortlist';
const LINK_URLS = 'ats_link_urls';
/** The API returns a link's token once (only its hash is stored), so the browser keeps the URL from the create response. */
export function rememberLink(id: string | number, url: string) {
  try { const m = JSON.parse(localStorage.getItem(LINK_URLS) ?? '{}'); m[String(id)] = url; localStorage.setItem(LINK_URLS, JSON.stringify(m)); } catch { /* ignore */ }
}
const knownLink = (id: string | number): string | null => { try { return JSON.parse(localStorage.getItem(LINK_URLS) ?? '{}')[String(id)] ?? null; } catch { return null; } };

export function ShortlistPage() {
  const { toast } = useApp();
  const [sl, setSl] = useState<Shortlist | null>(null);
  const [err, setErr] = useState(false);
  const id = localStorage.getItem(LAST_SHORTLIST);
  const load = useCallback(() => { if (id) api.shortlist(id).then(setSl).catch(() => setErr(true)); }, [id]);
  useEffect(load, [load]);
  if (!id) return <div className="page"><div className="empty">Nobody on the shortlist yet. Select rows on a ranked list and choose Shortlist.</div></div>;
  if (err) return <div className="page"><ErrorState what="Could not load the shortlist" onRetry={() => { setErr(false); load(); }} /></div>;
  if (!sl) return <div className="page muted">Loading…</div>;
  return (
    <div className="page stack">
      <h1>Shortlist and guest links</h1>
      <div className="card stack">
        <h2>People ({sl.items.length})</h2>
        {sl.items.map((r) => <div key={r.cv_id} className="row"><span className="grow">{r.display_name}</span><BandBadge band={r.band} score={r.score} />{r.answer && <span className="badge badge-info" title={r.answer.reason ?? ""}>{r.answer.action}</span>}</div>)}
      </div>
      <div className="card stack">
        <h2>Links</h2>
        {!sl.links?.length && <span className="muted">No links yet.</span>}
        {sl.links?.map((l) => (
          <div key={l.id} className="row">
            <span className="mono grow">{l.url || knownLink(l.id) ? absUrl((l.url || knownLink(l.id)) as string) : 'Link issued. The URL was shown once when it was created.'}</span>
            <span className={`badge ${l.status === 'active' ? 'badge-ok' : 'badge-lock'}`}>{l.status}</span>
            <span className="num muted">{countdown(l.expires_at)}</span>
            {l.status === 'active' && <button className="btn btn-secondary btn-sm" onClick={() => api.revokeLink(l.id).then(() => { toast('Link revoked'); load(); })}>Revoke</button>}
          </div>
        ))}
      </div>
    </div>
  );
}
