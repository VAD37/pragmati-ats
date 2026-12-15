// Review email surfaces (contract Q): the preview panel of the send modal (Q1) and the sent-email drawer of Shortlists (Q2).
// The email HTML comes from the API (tenant template, core/ats_core/mailtpl.py) and is shown in a sandboxed frame.
// Links in it open the guest page only while this browser holds the reviewer's link; otherwise they are inert.
import { useEffect, useState } from 'react';
import { mailApi } from '../../api.mail';
import type { FlowLink, Reviewer } from '../../types.flow';
import type { LinkMail, MailPreview } from '../../types.mail';
import { Button, Drawer, ErrorState, Segmented, Skeleton } from '../../components/ui';
import { fmtTime } from '../../util';
import { S } from '../../strings';
import { MAIL } from '../../strings/mail';
import '../../styles/mail.css';

const KEY = /\/g\/([^/?#]+)/;

/** The frame document: guest links get the real key when `url` is known (`mask` stands for it in the HTML), else lose their href. */
export function emailDoc(html: string, mask: string | null, url: string | null): string {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const real = url ? KEY.exec(url)?.[1] ?? null : null;
  doc.querySelectorAll('a[href]').forEach((a) => {
    const href = a.getAttribute('href') ?? '';
    if (!KEY.test(href)) return;
    if (real && mask && href.includes(`/g/${mask}`)) {
      a.setAttribute('href', href.replace(`/g/${mask}`, `/g/${real}`));
      a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener noreferrer');
    } else {
      a.removeAttribute('href');
    }
  });
  return `<!doctype html><html><head><meta charset="utf-8"><base target="_blank"></head><body style="margin:0">${doc.body.innerHTML}</body></html>`;
}

export function EmailView({ subject, html, mask, url, audience }: { subject: string; html: string; mask: string | null; url: string | null; audience: string }) {
  return (
    <div className="mail-view" data-testid="email">
      <div className="mail-subj"><span className="field-label">{MAIL.subject}</span><strong data-quote>{subject}</strong></div>
      <iframe className="mail-frame" title={MAIL.frameTitle(audience)} sandbox="allow-popups allow-popups-to-escape-sandbox" srcDoc={emailDoc(html, mask, url)} />
    </div>
  );
}

/** Q1: inline in the send modal. One tab per recipient when there are two or more. Nothing is created; links are inert. */
export function MailPreviewPanel({ sid, to, blind, hours }: { sid: string; to: Reviewer[]; blind: boolean; hours: 24 | 48 | 72 }) {
  const [who, setWho] = useState(to[0]?.audience ?? '');
  const [got, setGot] = useState<MailPreview | null>(null);
  const [err, setErr] = useState(false);
  const aud = to.some((r) => r.audience === who) ? who : to[0]?.audience ?? '';
  const load = () => {
    let live = true;
    setErr(false); setGot(null);
    mailApi.preview(sid, { audience: aud, blind, expiry_hours: hours }).then((m) => { if (live) setGot(m); }).catch(() => live && setErr(true));
    return () => { live = false; };
  };
  useEffect(load, [sid, aud, blind, hours]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="mail-preview" data-testid="mail-preview">
      {to.length > 1 && <Segmented size="sm" label={MAIL.preview} value={aud} onChange={setWho} options={to.map((r) => ({ id: r.audience, label: r.audience }))} />}
      {err ? <ErrorState title={MAIL.loadErr} onRetry={load} /> : got ? <EmailView subject={got.subject} html={got.html} mask={null} url={null} audience={aud} /> : <Skeleton rows={3} />}
    </div>
  );
}

const deliveryText = (m: LinkMail): string => (m.delivery.status === 'queued' ? S.evQueued : m.delivery.status === 'failed' ? S.evFailed : S.sent);

/** Q2: the `View email` action of one reviewer line, and its drawer. `url`: the reviewer's link when this browser holds it. */
export function ViewEmail({ sid, link, url }: { sid: string; link: FlowLink; url: string | null }) {
  const [open, setOpen] = useState(false);
  const [m, setM] = useState<LinkMail | null>(null);
  const [err, setErr] = useState(false);
  const load = () => { setErr(false); mailApi.ofLink(sid, link.id).then(setM).catch(() => setErr(true)); };
  useEffect(() => { if (open && !m) load(); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const audience = link.audience ?? '';
  if (!link.audience) return null;
  const at = m?.delivery.at ? fmtTime(m.delivery.at) : null;
  return (
    <>
      <Button size="sm" icon="eye" onClick={() => setOpen(true)}>{MAIL.view}</Button>
      {open && (
        <Drawer width={640} title={MAIL.drawerTitle(audience)} onClose={() => setOpen(false)} surface="mail"
          meta={m ? <span className="mail-facts"><span>{deliveryText(m)}</span>{at && <time dateTime={at.dateTime} title={at.title}>{at.text}</time>}{!url && <span>{MAIL.notStored}</span>}</span> : undefined}
          footer={<Button variant="primary" data-primary="" onClick={() => setOpen(false)}>{MAIL.done}</Button>}>
          {err ? <ErrorState title={MAIL.loadErr} onRetry={load} /> : m ? <EmailView subject={m.subject} html={m.html} mask={m.mask} url={url} audience={audience} /> : <Skeleton rows={4} />}
        </Drawer>
      )}
    </>
  );
}
