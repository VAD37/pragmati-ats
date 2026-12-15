// Link security line on one reviewer link (contract R1): scope, expiry, use, and Reissue. Own file so the reviewer row
// stays a one-line hook for every builder who adds to it.
import { useState } from 'react';
import { flow } from '../../api.flow';
import type { FlowLink } from '../../types.flow';
import { Button } from '../../components/ui';
import { fmtTime } from '../../util';
import { LINKSEC as L } from '../../strings/linksec';
import '../../styles/linksec.css';

const live = (l: FlowLink) => l.status === 'active' && new Date(l.expires_at).getTime() > Date.now();

/** The newest link of each reviewer with an address may be reissued (live or dead); an older one is already replaced. */
export function canReissue(links: FlowLink[], l: FlowLink): boolean {
  if (!l.audience || !l.email) return false;
  const i = links.indexOf(l);
  return !links.slice(i + 1).some((x) => (x.audience ?? '').toLowerCase() === (l.audience ?? '').toLowerCase());
}

export function LinkSecurity({ l, reissue, onReissued, toast }: {
  l: FlowLink; reissue: boolean; onReissued: (fresh: FlowLink) => void; toast: (m: string, kind?: 'err') => void;
}) {
  const [busy, setBusy] = useState(false);
  const on = live(l);
  const blind = l.scope ? l.scope.view === 'blind' : l.blind;
  const go = async () => {
    setBusy(true);
    try { const fresh = await flow.reissue(l.id); toast(L.reissued); onReissued(fresh); }
    catch { toast(L.failed, 'err'); }
    setBusy(false);
  };
  return (
    <div className="ls-line" data-testid="link-sec">
      {on && ( /* a dead link's line above already reads Revoked or Expired: only the use facts stay */
        <span className="ev-dots ls-facts">
          <span title={L.viewTip(blind)}>{L.readOnly}</span>
          <span>{L.thisShortlist}</span>
          <span className="num" title={fmtTime(l.expires_at).title}>{L.expires(fmtTime(l.expires_at).text)}</span>
        </span>
      )}
      <span className="ev-dots ls-use num">
        <span title={l.first_opened_at ? fmtTime(l.first_opened_at).text : undefined}>{l.opens && l.last_opened_at ? L.opened(l.opens, fmtTime(l.last_opened_at).text) : L.notOpened}</span>
        {!!l.blocked && <span className="ls-refused" title={L.refusedTip}>{L.refused(l.blocked)}</span>}
      </span>
      <span className="grow" />
      {reissue && <Button size="sm" icon="refresh" title={L.reissueTip} busy={busy} onClick={() => void go()}>{L.reissue}</Button>}
    </div>
  );
}
