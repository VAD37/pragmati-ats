// Shortlists (contract C8 as amended by H5, H10, K2, K3, K5): who has answered, who decided what, and the one next step per person.
import { Link, useSearchParams } from 'react-router-dom';
import { useCallback, useEffect, useState } from 'react';
import { flow } from '../api.flow';
import type { Decision, FlowItem, FlowLink, FlowShortlist, ShortlistSummary, SubmittalStatus } from '../types.flow';
import { ApprovalGraph, Button, Card, EmptyState, ErrorState, Flag, Icon, PageHead, Skeleton, Tag, type ApprovalState } from '../components/ui';
import { absUrl, fmtTime } from '../util';
import { useApp } from '../state';
import { S } from '../strings';
import { EV_DS } from '../strings/evidence';
import { ShortlistModal } from './ShortlistModal';
import '../styles/evidence.css';

const LINK_URLS = 'ats_link_urls';
/** The API returns a link's token once (only its hash is stored), so the browser keeps the URL from the send reply. */
export function rememberLink(id: string | number, url: string) {
  try { const m = JSON.parse(localStorage.getItem(LINK_URLS) ?? '{}'); m[String(id)] = url; localStorage.setItem(LINK_URLS, JSON.stringify(m)); } catch { /* storage blocked */ }
}
const knownLink = (id: string | number): string | null => { try { return JSON.parse(localStorage.getItem(LINK_URLS) ?? '{}')[String(id)] ?? null; } catch { return null; } };

type Outcome = 'ok' | 'hold' | 'no';
const outcomeOf = (action: string): Outcome => (/declin|\bpass\b/i.test(action) ? 'no' : /hold|change/i.test(action) ? 'hold' : 'ok');
const answerWord = (action: string): string => (/approve/i.test(action) ? S.evAnsApproved : /interview/i.test(action) ? S.evAnsInterview : /hold|change/i.test(action) ? S.evAnsHold : /declin/i.test(action) ? S.evAnsDeclined : /\bpass\b/i.test(action) ? S.evAnsPass : action);
const RANK: Record<Outcome, number> = { ok: 0, hold: 1, no: 2 };
const CLS: Record<Outcome, string> = { ok: 'sl-ok', hold: 'sl-hold', no: 'sl-no' };
const answered = (it: FlowItem): Decision[] => (it.decisions ?? []).filter((d) => d.action);
/** A person's standing so far: the least favourable answer any reviewer gave. */
const worst = (it: FlowItem): Decision | null => answered(it).sort((a, b) => RANK[outcomeOf(b.action as string)] - RANK[outcomeOf(a.action as string)])[0] ?? null;

const statusWord = (s: SubmittalStatus): string => (s === 'INTERVIEW_FINAL' ? S.stInterview : s === 'OFFER_ACCEPTED' ? S.stOffer : s === 'PLACED' ? S.stPlaced : S.stSubmitted);
const nextWord = (s: SubmittalStatus): string => (s === 'INTERVIEW_FINAL' ? S.nextInterview : s === 'OFFER_ACCEPTED' ? S.nextOffer : S.nextPlaced);
const hoursLeft = (iso: string) => Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 3_600_000));
const linkState = (l: FlowLink): string => (l.status === 'revoked' ? S.revoked : l.status !== 'active' || hoursLeft(l.expires_at) === 0 ? S.expired : S.expiresIn(hoursLeft(l.expires_at)));

const stageTip = (s: SubmittalStatus): string => (s === 'INTERVIEW_FINAL' ? S.evTipInterview : s === 'OFFER_ACCEPTED' ? S.evTipOffer : s === 'PLACED' ? S.evTipPlaced : S.evTipSubmitted);
const nextTip = (s: SubmittalStatus): string => (s === 'INTERVIEW_FINAL' ? S.evNextTipInterview : s === 'OFFER_ACCEPTED' ? S.evNextTipOffer : S.evNextTipPlaced);
const slaWord = (s: string): string => (s === 'escalated' ? EV_DS.slaEscalated : EV_DS.slaReminder);
const slaState = (s: string): ApprovalState => (s === 'escalated' ? 'SLA Escalated' : 'Auto-Reminder Sent');
/** What happened to the mail for this link, from `delivery.status`. */
export const deliveryWord = (l: FlowLink): string => (l.status === 'revoked' ? S.revoked : l.delivery?.status === 'queued' ? S.evQueued : l.delivery?.status === 'failed' ? S.evFailed : S.sent);

/** The actions on one review link: two labelled safe ones, and revoke as an icon that asks once before it acts. */
export function LinkActions({ url, onCopy, onRevoke }: { url: string | null; onCopy: () => void; onRevoke?: () => void }) {
  const [ask, setAsk] = useState(false);
  return (
    <>
      {url && <Button size="sm" icon="copy" onClick={onCopy}>{S.copyLink}</Button>}
      {url && <a className="btn btn-ghost btn-sm" href={absUrl(url)} target="_blank" rel="noopener noreferrer"><Icon name="external" />{S.openGuest}</a>}
      {onRevoke && (ask
        ? <Button size="sm" variant="danger" onBlur={() => setAsk(false)} onClick={() => { setAsk(false); onRevoke(); }}><span data-ds="revoke">{EV_DS.revokeLink}</span></Button>
        : <Button variant="icon" size="sm" icon="trash" title={EV_DS.revokeLink} onClick={() => setAsk(true)} />)}
    </>
  );
}

/** One node per reviewer (K3), from the same decisions the lines below show: all approved, any decline, any hold, else pending. */
function reviewerNodes(d: FlowShortlist): { label: string; state: ApprovalState; by?: string }[] {
  return d.links.filter((l) => l.audience).map((l) => {
    const mine = d.items.map((it) => (it.decisions ?? []).find((x) => String(x.link_id) === String(l.id))).filter((x): x is Decision => !!x);
    const done = mine.filter((x) => x.action);
    const outs = done.map((x) => outcomeOf(x.action as string));
    const state: ApprovalState = mine.length > 0 && done.length === mine.length && outs.every((o) => o === 'ok') ? 'Approved' : outs.includes('no') ? 'Declined' : outs.includes('hold') ? 'Hold' : 'Pending';
    // A waiting reviewer the system has chased shows the DS state instead of Pending.
    const chased: ApprovalState = state === 'Pending' && l.sla ? slaState(l.sla) : state;
    return { label: l.audience as string, state: chased, by: l.email ?? undefined };
  });
}

export function ShortlistPage() {
  const { toast, term, session, cfg } = useApp();
  const [sp] = useSearchParams();
  const wantJob = sp.get('job');
  const [list, setList] = useState<ShortlistSummary[] | null>(null);
  const [details, setDetails] = useState<Record<string, FlowShortlist>>({});
  const [err, setErr] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [sending, setSending] = useState<FlowShortlist | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const viewer = session.role === 'viewer';
  const canMove = !viewer && (!cfg.permissions.submittal_status || cfg.permissions.submittal_status.includes(session.role));
  const downstream = cfg.adapters.includes('bench_erp') ? 'Bench ERP' : 'VN-PaySync';

  const load = useCallback(() => flow.shortlists(true).then(async (all) => {
    const ds = await Promise.all(all.slice(0, 12).map((s) => flow.shortlist(s.id).catch(() => null)));
    setList(all); setErr(false);
    setDetails(Object.fromEntries(ds.filter((d): d is FlowShortlist => !!d).map((d) => [d.id, d])));
    return all;
  }).catch(() => { setErr(true); return null; }), []);
  useEffect(() => {
    void load().then((all) => { const hit = wantJob && all?.find((s) => s.sent_at && s.job_id === wantJob); if (hit) setOpen(hit.id); });
    const t = setInterval(() => void load(), 5000);
    return () => clearInterval(t);
  }, [load, wantJob]);

  const title = term('nav_3', S.navLinks);
  if (err && !list) return <div className="page"><PageHead title={title} /><ErrorState title={S.shortlistsErr} onRetry={() => void load()} /></div>;
  if (!list) return <div className="page"><PageHead title={title} /><Skeleton rows={4} /></div>;

  const sent = list.filter((s) => s.sent_at);
  const lastSent = (job: string) => sent.filter((s) => s.job_id === job).map((s) => String(s.sent_at)).sort().pop() ?? '';
  const unsent = list.filter((s) => !s.sent_at && s.n_items > 0 && String(s.created_at ?? '') > lastSent(s.job_id))[0];
  const unsentDetail = unsent ? details[unsent.id] : undefined;
  const sendWord = term('send_shortlist', 'Send to Risk');

  const copy = (url: string) => { void navigator.clipboard?.writeText(absUrl(url)); toast(S.linkCopied); };
  const revoke = async (l: FlowLink) => { try { await flow.revoke(l.id); toast(S.linkRevoked); void load(); } catch { toast(S.saveFailed, 'err'); } };
  const move = async (it: FlowItem) => {
    if (it.submittal_id == null || !it.next_status) return;
    setBusy(it.submittal_id);
    try {
      const r = await flow.move(it.submittal_id, it.next_status);
      // the reply is the new truth for this row: show it now, then let the poll confirm (a poll already in flight could still carry the old stage)
      const sub = it.submittal_id;
      setDetails((d) => Object.fromEntries(Object.entries(d).map(([k, sl]) => [k, { ...sl, items: sl.items.map((x) => (x.submittal_id === sub ? { ...x, status: r.status, next_status: r.next_status, sync: r.sync } : x)) }])));
      toast(S.stepSaved);
      setTimeout(() => void load(), 1300);
    }
    catch { toast(S.stepFailed, 'err'); }
    setBusy(null);
  };

  if (!sent.length && !unsent) {
    return (
      <div className="page">
        <PageHead title={title} />
        <EmptyState title={S.emptyShortlists} icon="send" action={<Link className="btn btn-primary" data-primary="" data-testid="primary-action" to="/">{S.openJobs(term('job_plural', S.navJobs))}</Link>} />
      </div>
    );
  }

  const rowTags = (d: FlowShortlist | undefined) => {
    const counts = new Map<string, { n: number; out: Outcome }>();
    (d?.items ?? []).forEach((it) => { const w = worst(it); if (!w) return; const k = answerWord(w.action as string); counts.set(k, { n: (counts.get(k)?.n ?? 0) + 1, out: outcomeOf(w.action as string) }); });
    return [...counts.entries()].sort((a, b) => RANK[a[1].out] - RANK[b[1].out]).map(([k, v]) => <span key={k} className={`tag ${CLS[v.out]} num`} data-testid="tag">{v.n} {k}</span>);
  };

  const person = (it: FlowItem) => {
    const alias = it.alias ?? it.ref ?? '';
    const ds = it.decisions ?? [];
    const go = !!it.decided && ds.every((x) => x.action && outcomeOf(x.action) === 'ok');
    const moved = !!it.status && it.status !== 'SUBMITTED';
    return (
      <li key={it.cv_id} className="sl-person" data-testid="person">
        <div className="sl-person-head">
          <strong data-quote>{alias && cfg.guest.always_blind ? alias : alias && alias !== it.display_name ? `${alias} · ${it.display_name}` : it.display_name}</strong>
          {it.decided && <span title={S.evDecidedTip}><Tag icon="check">{S.decided}</Tag></span>}
          {it.held && <Flag tone="lock" title={it.held_reason ?? undefined}>{S.heldBack}</Flag>}
          <span className="grow" />
          {it.sync && <Tag icon={it.sync.state === 'sent' ? 'check' : 'clock'}>{it.sync.state === 'sent' ? S.sentToSystem(downstream) : it.sync.state === 'held' ? S.syncHeld : S.syncQueued}</Tag>}
          {it.status && <span className="ev-dots sl-stage" title={stageTip(it.status)} data-testid="stage"><span>{S.evStage}</span><strong>{statusWord(it.status)}</strong></span>}
          {(go || moved) && it.next_status && it.submittal_id != null && canMove && <Button size="sm" icon="chevron-right" title={nextTip(it.next_status)} busy={busy === it.submittal_id} onClick={() => void move(it)}>{nextWord(it.next_status)}</Button>}
        </div>
        <ul className="sl-decisions">
          {ds.map((x) => {
            const out = x.action ? outcomeOf(x.action) : null;
            return (
              <li key={String(x.link_id)} data-testid="decision">
                <i className={`sl-dot ${out ?? ''}`} />
                <span data-quote>{x.audience ?? S.openGuest}</span>
                <span className={`tag ${out ? CLS[out] : ''}`}>{x.action ? answerWord(x.action) : S.ansPending}</span>
                {x.at && <time data-quote className="num muted" {...fmtTime(x.at)} />}
                {x.decision_hash && <span className="mono muted sl-hash" data-ds="decision-hash" title="decision_hash">{x.decision_hash}</span>}
                {x.reason && <div className="sl-reason" data-quote>{x.reason}</div>}
              </li>
            );
          })}
        </ul>
      </li>
    );
  };

  return (
    <>
    <div className="page">
      <PageHead title={title} />
      {unsent && (
        <Card>
          <div className="sl-unsent" data-testid="not-sent">
            <strong className="num">{S.notSent(unsent.n_items)}</strong>
            <span className="sec" data-quote>{unsent.job_title}{unsentDetail ? ` · ${unsentDetail.items.map((i) => i.display_name).join(', ')}` : ''}</span>
            <span className="grow" />
            <Button variant="primary" icon="send" data-primary="" disabled={viewer || !unsentDetail} onClick={() => unsentDetail && setSending(unsentDetail)}>{`${sendWord} (${unsent.n_items})`}</Button>
          </div>
        </Card>
      )}
      {sent.length > 0 && (
        <Card title={S.sent} count={sent.length} flush>
          <ul className="list" data-testid="list">
            {sent.map((s) => {
              const d = details[s.id]; const isOpen = open === s.id;
              const nodes = d ? reviewerNodes(d) : [];
              const live = s.links.some((l) => l.status === 'active' && hoursLeft(l.expires_at) > 0);
              return (
                <li key={s.id} className="sl-row-wrap">
                  <div className={`list-row ${isOpen ? 'sel' : ''}`} data-testid="row" role="button" tabIndex={0} aria-expanded={isOpen} title={S.showAnswers}
                    onClick={() => setOpen(isOpen ? null : s.id)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(isOpen ? null : s.id); } }}>
                    <Icon name={isOpen ? 'chevron-down' : 'chevron-right'} size={14} />
                    <strong className="row-title sl-title" data-quote>{s.job_title}</strong>
                    <span className="num">{S.answeredOf(s.answered, s.n_items)}</span>
                    <span className="row-tags grow">{rowTags(d)}</span>
                    {!live && s.links[0] && <Flag tone="lock">{linkState(s.links[0])}</Flag>}
                  </div>
                  {isOpen && d && (
                    <div className="sl-detail">
                      <div className="sl-top">
                        {nodes.length > 1 && <ApprovalGraph nodes={nodes} />}
                        <ul className="sl-links">
                          {d.links.map((l) => {
                            const url = l.url || knownLink(l.id); const on = l.status === 'active' && hoursLeft(l.expires_at) > 0;
                            return (
                              <li key={String(l.id)} data-testid="link-line" title={S.demoMail}>
                                <Icon name="link" size={14} />
                                <span className="ev-dots">
                                  <strong data-quote>{l.audience ?? S.openGuest}</strong>
                                  {l.email && <span data-quote>{l.email}</span>}
                                  <span>{deliveryWord(l)}</span>
                                  {l.status !== 'revoked' && <span className="muted num">{linkState(l)}</span>}
                                </span>
                                {l.sla && <span className={`tag ${l.sla === 'escalated' ? 'sl-no' : 'sl-hold'}`} data-ds="sla" data-testid="sla">{slaWord(l.sla)}</span>}
                                <span className="grow" />
                                {on && <LinkActions url={url} onCopy={() => url && copy(url)} onRevoke={viewer ? undefined : () => void revoke(l)} />}
                              </li>
                            );
                          })}
                        </ul>
                      </div>
                      <ul className="sl-people">{d.items.map(person)}</ul>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </Card>
      )}
    </div>
    {sending && <ShortlistModal jobId={sending.job_id} jobTitle={sending.job_title ?? ''} rows={sending.items} shortlistId={sending.id} onClose={() => { setSending(null); void load(); }} />}
    </>
  );
}
