// Shortlists (contract C8 as amended by H5, H10, K2, K3, K5, Q1, Q4, T): who has answered, who decided what, and the one next step per person.
import { Link, useSearchParams } from 'react-router-dom';
import { poll } from '../poll';
import { useCallback, useEffect, useRef, useState } from 'react';
import { flow } from '../api.flow';
import type { Decision, FlowItem, FlowLink, FlowShortlist, ShortlistSummary, SubmittalStatus } from '../types.flow';
import { ApprovalGraph, Button, Card, EmptyState, ErrorState, Flag, Icon, Menu, PageHead, Skeleton, Tag, type ApprovalState } from '../components/ui';
import { absUrl, fmtTime } from '../util';
import { useApp } from '../state';
import { S } from '../strings';
import { EV_DS } from '../strings/evidence';
import { ShortlistModal } from './ShortlistModal';
import { ViewEmail } from './mail/EmailView';
import { LinkSecurity, canReissue } from './shortlist/LinkSecurity';
import { LINKSEC } from '../strings/linksec';
import { HIRE } from '../strings/hire';
import { MAIL } from '../strings/mail';
import { forgetLink, knownLink, liveReviewLink, rememberLink } from '../reviewLinks';
import { AskAgain, StepFacts, StepRow, type StepSend } from './shortlist/HireSteps';
import '../styles/evidence.css';

type Outcome = 'ok' | 'hold' | 'no';
const outcomeOf = (action: string): Outcome => (/declin|\bpass\b/i.test(action) ? 'no' : /hold|change/i.test(action) ? 'hold' : 'ok');
const answerWord = (action: string): string => (/approve/i.test(action) ? S.evAnsApproved : /interview/i.test(action) ? S.evAnsInterview : /hold|change/i.test(action) ? S.evAnsHold : /declin/i.test(action) ? S.evAnsDeclined : /\bpass\b/i.test(action) ? S.evAnsPass : action);
const RANK: Record<Outcome, number> = { ok: 0, hold: 1, no: 2 };
const CLS: Record<Outcome, string> = { ok: 'sl-ok', hold: 'sl-hold', no: 'sl-no' };

/** The API takes one reminder per link per hour: the button stays away for that hour. */
const remindedLately = (l: FlowLink): boolean => !!l.sla?.reminded_at && Date.now() - new Date(l.sla.reminded_at).getTime() < 3_600_000;

export interface TrailLine extends Decision { out: Outcome | null; word: string }
/** Everything the screen says about answers comes from here: the decision lines per person, the row's summary chips (each
 *  person's least favourable answer) and the graph node per reviewer (all approved, any decline, any hold, else pending). */
export function decisionTrail(d: Pick<FlowShortlist, 'items' | 'links'>) {
  const people = d.items.map((it) => {
    const lines: TrailLine[] = (it.decisions ?? []).map((x) => ({ ...x, out: x.action ? outcomeOf(x.action) : null,
      word: x.action ? answerWord(x.action) : x.reset ? (x.reset.kind === 'ask_again' ? HIRE.askedAgain : HIRE.offerChanged) : S.ansPending }));
    // a person counts in the chips only once every reviewer answered (the header's "decided"): one approval and one pending is not "Approved"
    const done = !it.withdrawn && lines.length > 0 && lines.every((l) => l.out);
    const worst = done ? lines.filter((l) => l.out).sort((a, b) => RANK[b.out as Outcome] - RANK[a.out as Outcome])[0] ?? null : null;
    return { it, lines, worst };
  });
  const counts = new Map<string, { n: number; out: Outcome }>();
  people.forEach((p) => { if (p.worst) counts.set(p.worst.word, { n: (counts.get(p.worst.word)?.n ?? 0) + 1, out: p.worst.out as Outcome }); });
  const tags = [...counts.entries()].sort((a, b) => RANK[a[1].out] - RANK[b[1].out]).map(([word, v]) => ({ word, n: v.n, out: v.out }));
  // one node per reviewer: a reissued link replaces the older one of the same audience (its answers moved with it)
  const firstAt = (a: string | null) => d.links.findIndex((x) => x.audience === a);  // a reviewer keeps its place in the graph after a reissue
  const nodes = d.links.filter((l, i) => l.audience && !d.links.slice(i + 1).some((x) => x.audience === l.audience)).sort((x, y) => firstAt(x.audience) - firstAt(y.audience)).map((l) => {
    const outs = people.filter((p) => !p.it.withdrawn && !p.it.current_review_id).flatMap((p) => p.lines.filter((x) => String(x.link_id) === String(l.id))).map((x) => x.out);
    const state: ApprovalState = outs.length > 0 && outs.every((o) => o === 'ok') ? 'Approved' : outs.includes('no') ? 'Declined' : outs.includes('hold') ? 'Hold' : 'Pending';
    const owes = outs.includes(null);
    // A waiting reviewer past the SLA shows the DS state; one a person reminded reads "Reminded {time}" ("Auto-Reminder Sent" is for a system reminder, none today).
    const escalated = state === 'Pending' && l.sla?.state === EV_DS.slaEscalated;
    const text = state === 'Pending' && !escalated && l.sla?.reminded_at ? `${S.evReminded} ${fmtTime(l.sla.reminded_at).text}` : undefined;
    return { label: l.audience as string, link_id: l.id, owes, state: escalated ? EV_DS.slaEscalated as ApprovalState : state, text, by: l.email ?? undefined };
  });
  return { people, tags, nodes };
}

const OUT_WORD: Partial<Record<SubmittalStatus, () => string>> = { REJECTED: () => S.evRejected, WITHDRAWN: () => S.evWithdrawn, CANCELLED: () => S.evCancelled };
const statusWord = (s: SubmittalStatus): string => OUT_WORD[s]?.() ?? (s === 'INTERVIEW_FINAL' ? S.stInterview : s === 'OFFER_ACCEPTED' ? S.stOffer : s === 'PLACED' ? S.stPlaced : S.stSubmitted);
const nextWord = (s: SubmittalStatus): string => (s === 'INTERVIEW_FINAL' ? S.nextInterview : s === 'OFFER_ACCEPTED' ? S.nextOffer : S.nextPlaced);
const hoursLeft = (iso: string) => Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 3_600_000));
const linkState = (l: FlowLink): string => (l.status === 'revoked' ? S.revoked : l.status !== 'active' || hoursLeft(l.expires_at) === 0 ? S.expired : S.expiresIn(hoursLeft(l.expires_at)));

const stageTip = (s: SubmittalStatus): string => (OUT_WORD[s] ? S.evTipOut : s === 'INTERVIEW_FINAL' ? S.evTipInterview : s === 'OFFER_ACCEPTED' ? S.evTipOffer : s === 'PLACED' ? S.evTipPlaced : S.evTipSubmitted);
const nextTip = (s: SubmittalStatus): string => (s === 'INTERVIEW_FINAL' ? S.evNextTipInterview : s === 'OFFER_ACCEPTED' ? S.evNextTipOffer : S.evNextTipPlaced);
/** Review links are usable independently of the demo mail adapter. */
export const deliveryWord = (l: FlowLink): string => (l.status === 'revoked' ? S.revoked : !liveReviewLink(l) ? S.expired : MAIL.linkReady);

/** Copy a review link, open the demo reviewer view, or revoke after confirmation. */
export function LinkActions({ url, onCopy, onRevoke, guideLabel }: { guideLabel?: string; url: string | null; onCopy: () => void; onRevoke?: () => void }) {
  const { session } = useApp();
  const [ask, setAsk] = useState(false);
  return (
    <>
      {url && <Button size="sm" icon="copy" onClick={onCopy}>{S.copyLink}</Button>}
      {url && !session.pilot && <a className={`btn btn-sm ${guideLabel ? 'btn-primary' : 'btn-ghost'}`} data-primary={guideLabel ? '' : undefined} href={absUrl(url)} target="_blank" rel="noopener noreferrer"><Icon name="external" />{guideLabel ?? S.openGuest}</a>}
      {onRevoke && (ask
        ? <Button size="sm" variant="danger" onBlur={() => setAsk(false)} onClick={() => { setAsk(false); onRevoke(); }}><span data-ds="revoke">{EV_DS.revokeLink}</span></Button>
        : <Button variant="icon" size="sm" icon="trash" title={EV_DS.revokeLink} onClick={() => setAsk(true)} />)}
    </>
  );
}

/** Empty drafts still supersede older drafts for the same job. A send supersedes any earlier draft. */
export function shortlistOrder(rows: ShortlistSummary[]) {
  const newest = new Map<string, ShortlistSummary>();
  const ordered = [...rows].sort((a, b) => (b.sent_at ?? b.created_at ?? '').localeCompare(a.sent_at ?? a.created_at ?? ''));
  for (const s of ordered) if (!newest.has(s.job_id)) newest.set(s.job_id, s);
  const unsent = [...newest.values()].find((s) => !s.sent_at && s.n_items > 0);
  return { sent: ordered.filter((s) => s.sent_at), unsent };
}

export function detailQueue(rows: ShortlistSummary[], open: string | null, seen: Record<string, string>) {
  const { sent, unsent } = shortlistOrder(rows);
  const want = sent.filter((s, i) => s.id === open || (i < 12 && seen[s.id] !== JSON.stringify(s)));
  if (unsent && seen[unsent.id] !== JSON.stringify(unsent)) want.push(unsent);
  return want;
}

export function ShortlistPage() {
  const { toast, term, session, cfg, podFilter } = useApp();
  const [sp] = useSearchParams();
  const wantJob = sp.get('job');
  const [listAll, setList] = useState<ShortlistSummary[] | null>(null);
  const list = listAll && podFilter ? listAll.filter((s) => s.pod_id === podFilter) : listAll;
  const [details, setDetails] = useState<Record<string, FlowShortlist>>({});
  const [err, setErr] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [sending, setSending] = useState<FlowShortlist | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const viewer = session.role === 'viewer';
  const canMove = !viewer && (!cfg.permissions.submittal_status || cfg.permissions.submittal_status.includes(session.role));
  const downstream = cfg.adapters.includes('bench_erp') ? 'Bench ERP' : 'VN-PaySync';
  const downTerm = term('downstream', downstream);
  const [chasing, setChasing] = useState<string | null>(null);
  const [closing, setClosing] = useState<{ id: number; status: 'WITHDRAWN' | 'REJECTED'; why: string } | null>(null);

  const seen = useRef<Record<string, string>>({}); // the summary each kept detail was read with
  const openRef = useRef(open); openRef.current = open;
  // details: the open shortlist every round; another one only the first time and when its summary changed (an answer, a link)
  const load = useCallback(() => flow.shortlists(true).then(async (all) => {
    const visible = all.filter((s) => !podFilter || s.pod_id === podFilter);
    const want = detailQueue(visible, openRef.current, seen.current);
    const ds = await Promise.all(want.map((s) => flow.shortlist(s.id).then((d) => { seen.current[s.id] = JSON.stringify(s); return d; }).catch(() => null)));
    setList(all); setErr(false);
    setDetails((was) => ({ ...was, ...Object.fromEntries(ds.filter((d): d is FlowShortlist => !!d).map((d) => [d.id, d])) }));
    return shortlistOrder(visible).sent;
  }).catch(() => { setErr(true); return null; }), [podFilter]);
  useEffect(() => { if (open) void flow.shortlist(open).then((d) => setDetails((was) => ({ ...was, [d.id]: d }))).catch(() => undefined); }, [open]);
  useEffect(() => {
    let first = true;
    return poll(() => load().then((all) => {
      if (!first) return;
      first = false;
      const hit = wantJob && all?.find((s) => s.sent_at && s.job_id === wantJob);
      if (hit) setOpen(hit.id);
    }), 15_000);
  }, [load, wantJob]);

  const title = term('nav_3', S.navLinks);
  if (err && !list) return <div className="page"><PageHead title={title} /><ErrorState title={S.shortlistsErr} onRetry={() => void load()} /></div>;
  if (!list) return <div className="page"><PageHead title={title} /><Skeleton rows={4} /></div>;

  const { sent, unsent } = shortlistOrder(list);
  const byJob = new Map<string, number>();
  const rounds = new Map<string, number>();
  for (const row of [...sent].reverse()) {
    const n = 1 + (byJob.get(row.job_id) ?? 0);
    byJob.set(row.job_id, n);
    rounds.set(row.id, n);
  }
  const unsentDetail = unsent ? details[unsent.id] : undefined;
  const sendWord = term('send_shortlist', 'Send to Risk');

  const copy = async (url: string) => {
    try { await navigator.clipboard.writeText(absUrl(url)); toast(S.linkCopied); }
    catch { toast(MAIL.copyFailed, 'err'); }
  };
  const replaceLink = (sid: string, old: FlowLink, fresh?: FlowLink) => {
    forgetLink(old);
    if (fresh?.url) rememberLink(fresh, fresh.url);
    setDetails((prev) => {
      const sl = prev[sid];
      if (!sl) return prev;
      const links = sl.links.map((l) => l.id === old.id ? { ...l, status: 'revoked' } : l);
      return { ...prev, [sid]: { ...sl, links: fresh ? [...links, { ...fresh, token: null }] : links } };
    });
    void load();
  };
  const revoke = async (sid: string, l: FlowLink) => {
    try { await flow.revoke(l.id); replaceLink(sid, l); toast(S.linkRevoked); }
    catch { toast(S.saveFailed, 'err'); }
  };
  const remind = async (sid: string, l: FlowLink) => {
    setChasing(String(l.id));
    try { await flow.remind(sid, l.id); toast(S.evReminded); await load(); }
    catch (e) { toast((e as { status?: number } | null)?.status === 409 ? S.evRemindSoon : S.saveFailed, 'err'); }
    setChasing(null);
  };
  const exportCsv = async (d: FlowShortlist, audit = false) => {
    try {
      const url = URL.createObjectURL(new Blob([await (audit ? flow.linkAudit(d.id) : flow.exportCsv(d.id))], { type: 'text/csv;charset=utf-8' }));
      const a = Object.assign(document.createElement('a'), { href: url, download: audit ? `link-audit-${d.id}.csv` : `shortlist-${d.id}.csv` });
      document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    } catch { toast(S.evExportFailed, 'err'); }
  };
  /** Print the open shortlist only: the print stylesheet hides the shell and every closed row while this class is on. */
  const print = () => {
    const root = document.documentElement; root.classList.add('sl-print');
    const done = () => { root.classList.remove('sl-print'); window.removeEventListener('afterprint', done); };
    window.addEventListener('afterprint', done); window.print();
  };
  const closeSubmission = async () => {
    if (!closing || !closing.why.trim()) return;
    setBusy(closing.id);
    try { await flow.move(closing.id, closing.status, closing.why.trim()); toast(S.stepSaved); setClosing(null); await load(); }
    catch { toast(S.stepFailed, 'err'); }
    setBusy(null);
  };
  /** Patch one person's row everywhere it shows, from a reply that is the new truth; the poll confirms later. */
  const patch = (sub: number, f: Partial<FlowItem>) => setDetails((d) => Object.fromEntries(Object.entries(d).map(([k, sl]) => [k, { ...sl, items: sl.items.map((x) => (x.submittal_id === sub ? { ...x, ...f } : x)) }])));
  const move = async (it: FlowItem, step?: StepSend) => {
    if (it.submittal_id == null || !it.next_status) return;
    setBusy(it.submittal_id);
    try {
      const r = await flow.move(it.submittal_id, it.next_status, undefined, step);
      // the reply is the new truth for this row: show it now, then let the poll confirm (a poll already in flight could still carry the old stage)
      patch(it.submittal_id, { status: r.status, next_status: r.next_status, sync: r.sync, ...(r.interview !== undefined ? { interview: r.interview, offer: r.offer } : {}) });
      toast(it.next_status === 'INTERVIEW_FINAL' ? HIRE.interviewSet : it.next_status === 'OFFER_ACCEPTED' ? HIRE.offerSaved : S.stepSaved);
      setTimeout(() => void load(), 1300);
    }
    catch (e) {
      const msg = (e as { status?: number } | null)?.status === 409 ? String((e as Error | null)?.message ?? '') : '';
      const elsewhere = /locked_elsewhere/.test(msg);
      // another pod made them finalist first (contract Q4); a reviewer still owes an approval; the position budget said no (contract T1)
      toast(elsewhere ? S.lockedElsewhere : /not_approved/.test(msg) ? HIRE.notApproved : /over_budget/.test(msg) ? HIRE.overBudget : S.stepFailed, 'err');
      if (msg) void load();
    }
    setBusy(null);
  };
  const editOffer = async (it: FlowItem, amount: number): Promise<boolean> => {
    if (it.submittal_id == null) return false;
    setBusy(it.submittal_id);
    let done = false;
    try {
      const r = await flow.editOffer(it.submittal_id, amount);
      patch(it.submittal_id, { offer: r.offer, frozen: r.frozen, waiting: r.waiting });
      toast(HIRE.offerSaved); done = true;
      void load();
    } catch (e) { toast(/over_budget/.test(String((e as Error | null)?.message ?? '')) ? HIRE.overBudget : S.saveFailed, 'err'); }
    setBusy(null);
    return done;
  };
  const askAgain = async (sid: string, ref: string, audience: string, note: string): Promise<boolean> => {
    try { await flow.askAgain(sid, ref, audience, note); toast(HIRE.askedAgain); await load(); return true; }
    catch { toast(S.saveFailed, 'err'); return false; }
  };

  if (!sent.length && !unsent) {
    return (
      <div className="page">
        <PageHead title={title} />
        <EmptyState title={S.emptyShortlists} icon="send" action={<Link className="btn btn-primary" data-primary="" data-testid="primary-action" to="/">{S.openJobs(term('job_plural', S.navJobs))}</Link>} />
      </div>
    );
  }

  const person = ({ it, lines }: ReturnType<typeof decisionTrail>['people'][number], sid: string) => {
    const alias = it.alias ?? it.ref ?? '';
    const go = !!it.decided && lines.every((x) => x.out === 'ok');
    const moved = !!it.status && it.status !== 'SUBMITTED';
    // the API's order rule (contract T1): a step only once every reviewer approved; a person moved before any link has nobody to wait for
    const reserve = cfg.hire_steps?.reserve_on_interview;
    const unavailable = it.withdrawn && !(it.status && OUT_WORD[it.status]);
    const reserved = reserve && !unavailable && (it.status === 'INTERVIEW_FINAL' || it.status === 'OFFER_ACCEPTED');
    const active = !it.current_review_id && !it.withdrawn && !it.held && !!it.next_status && it.submittal_id != null && canMove;
    const canStep = active && closing?.id !== it.submittal_id && !it.frozen
      && (go || (moved && lines.length === 0 && !cfg.hire_steps?.required_reviewers?.length));
    const owed = !it.current_review_id && !it.withdrawn && it.next_status ? (it.waiting ?? lines.filter((x) => !x.out).map((x) => x.audience ?? '')) : [];
    return (
      <li key={it.cv_id} className="sl-person" data-testid="person">
        <div className="sl-person-head">
          <strong data-quote>{alias && cfg.guest.always_blind ? alias : alias && alias !== it.display_name ? `${alias} · ${it.display_name}` : it.display_name}</strong>
          {it.held && <Flag tone="lock" title={it.held_reason ?? undefined}>{S.heldBack}</Flag>}
          {unavailable && <><Flag tone="lock">{HIRE.unavailable}</Flag><Button size="sm" variant="ghost" onClick={() => void load()}>{HIRE.refresh}</Button></>}
          {it.current_review_id != null && <Button size="sm" variant="ghost" onClick={() => {
            setOpen(sent.find((s) => String(s.id) === String(it.current_review_id))?.id ?? null);
            document.getElementById('review-' + it.current_review_id)?.scrollIntoView?.({ block: 'start' });
          }}>{HIRE.current}</Button>}
          {reserved && <Tag>{HIRE.reserved}</Tag>}
          <span className="grow" />
          {it.sync && <Link to="/handoffs" className="sl-sync" data-testid="sync-link"><Tag icon={it.sync.state === 'sent' ? 'check' : it.sync.state === 'failed' ? 'x' : 'clock'}>{it.sync.state === 'sent' ? S.sentToSystem(downstream) : it.sync.state === 'held' ? S.syncHeld : it.sync.state === 'failed' ? S.syncFailed : S.syncQueued}</Tag></Link>}
          {it.status && <span className="ev-dots sl-stage" title={`${stageTip(it.status)} · ${statusWord('PLACED')} → ${downTerm}`} data-testid="stage"><span>{S.evStage}</span><strong>{statusWord(it.status)}</strong></span>}
          {owed.length > 0 && <span className="muted" data-testid="waiting">{HIRE.waiting(owed.join(', '))}</span>}
          {canStep && it.next_status === 'PLACED' && <Button size="sm" icon="chevron-right" title={nextTip(it.next_status)} busy={busy === it.submittal_id} onClick={() => void move(it)}>{nextWord(it.next_status)} → <span data-quote>{downTerm}</span></Button>}
          {active && it.submittal_id != null && closing?.id !== it.submittal_id && <>
            <Button size="sm" variant="ghost" disabled={busy === it.submittal_id} onClick={() => setClosing({ id: it.submittal_id as number, status: 'WITHDRAWN', why: '' })}>{HIRE.withdraw}</Button>
            <Button size="sm" variant="ghost" disabled={busy === it.submittal_id} onClick={() => setClosing({ id: it.submittal_id as number, status: 'REJECTED', why: '' })}>{S.evReject}</Button>
          </>}
        </div>
        <StepFacts it={it} canEdit={active && closing?.id !== it.submittal_id && it.status === 'OFFER_ACCEPTED'} busy={busy === it.submittal_id} onEdit={(n) => editOffer(it, n)} />
        {canStep && it.next_status !== 'PLACED' && <StepRow reserve={reserve} key={`${it.submittal_id}-${it.next_status}`} it={it} offer={cfg.hire_steps?.offer} busy={busy === it.submittal_id} onSend={(b) => void move(it, b)} />}
        {active && closing && closing.id === it.submittal_id && (
          <form className="sl-reject" data-testid={closing.status === 'WITHDRAWN' ? 'withdraw' : 'reject'} onSubmit={(e) => { e.preventDefault(); void closeSubmission(); }}>
            {closing.status === 'WITHDRAWN' && <span>{reserved ? HIRE.releaseHint : HIRE.withdrawHint}</span>}
            <input className="input" autoFocus required maxLength={200} aria-label={S.evRejectWhy} placeholder={S.evRejectWhy} value={closing.why} onChange={(e) => setClosing({ ...closing, why: e.target.value })} />
            <Button size="sm" variant="danger" type="submit" disabled={!closing.why.trim()} busy={busy === it.submittal_id}>{closing.status === 'WITHDRAWN' ? HIRE.withdrawDo : S.evRejectDo}</Button>
            <Button size="sm" variant="ghost" onClick={() => setClosing(null)}>{S.cancel}</Button>
          </form>
        )}
        <ul className="sl-decisions">
          {it.status && OUT_WORD[it.status] && (
            <li data-testid="exit-line">
              <i className="sl-dot no" />
              <span className="tag sl-no">{statusWord(it.status)}</span>
              {it.exit_reason && <div className="sl-reason" data-quote>{it.exit_reason}</div>}
            </li>
          )}
          {lines.map((x) => {
            const out = x.out;
            return (
              <li key={String(x.link_id)} data-testid="decision">
                <i className={`sl-dot ${out ?? ''}`} />
                <span data-quote>{x.audience ?? S.openGuest}</span>
                <span className={`tag ${out ? CLS[out] : ''}`} title={!out && x.reset?.kind === 'offer_changed' ? HIRE.reopenedTip(x.audience ?? '') : undefined}>{x.word}</span>
                {x.at && <time data-quote className="num muted" {...fmtTime(x.at)} />}
                {x.decision_hash && <span className="mono muted sl-hash" data-ds="decision-hash" title="decision_hash">{x.decision_hash}</span>}
                {out === 'hold' && active && closing?.id !== it.submittal_id && x.audience && x.link_status === 'active' && <AskAgain audience={x.audience} onSend={(note) => askAgain(sid, it.ref ?? alias, x.audience as string, note)} />}
                {x.reason && <div className="sl-reason" data-quote>{x.reason}</div>}
                {!out && x.reset?.note && <div className="sl-reason" data-quote>{x.reset.note}</div>}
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
        <Card title={S.sent} flush>
          <ul className="list" data-testid="list">
            {sent.map((s) => {
              const d = details[s.id]; const isOpen = open === s.id;
              const trail = d ? decisionTrail(d) : null; const nodes = trail?.nodes ?? [];
              const live = s.links.some((l) => l.status === 'active' && hoursLeft(l.expires_at) > 0);
              return (
                <li key={s.id} id={`review-${s.id}`} className={`sl-row-wrap ${isOpen ? 'sl-open' : ''}`}>
                  <div className={`list-row ${isOpen ? 'sel' : ''}`} data-testid="row" role="button" tabIndex={0} aria-expanded={isOpen} title={S.showAnswers}
                    onClick={() => setOpen(isOpen ? null : s.id)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(isOpen ? null : s.id); } }}>
                    <Icon name={isOpen ? 'chevron-down' : 'chevron-right'} size={14} />
                    <span className="sl-title">
                      <strong className="row-title" data-quote>{s.job_title}</strong>
                      <span className="sl-stamp num muted">
                        {(byJob.get(s.job_id) ?? 0) > 1 && <span>{S.reviewRound(rounds.get(s.id)!)}</span>}
                        <time data-quote {...fmtTime(s.sent_at)} />
                      </span>
                    </span>
                    <span className="num">{S.decidedOf(s.decided, s.n_items)}</span>
                    <span className="row-tags grow">{(trail?.tags ?? []).map((t) => <span key={t.word} className={`tag ${CLS[t.out]} num`} data-testid="tag">{t.n} {t.word}</span>)}</span>
                    {!live && s.links[0] && <Flag tone="lock">{linkState(s.links[0])}</Flag>}
                  </div>
                  {isOpen && d && trail && (
                    <div className="sl-detail">
                      <div className="sl-detail-head">
                        <span className="muted">{session.pilot ? MAIL.manual : MAIL.demo}</span>
                        <span className="grow" />
                        <Menu label={S.evExport} icon="download" items={[{ id: 'csv', label: 'CSV', icon: 'file', onSelect: () => void exportCsv(d) }, { id: 'audit', label: LINKSEC.audit, icon: 'shield', onSelect: () => void exportCsv(d, true) }, { id: 'print', label: S.evPrint, icon: 'list', onSelect: print }]} />
                      </div>
                      <div className="sl-top">
                        {nodes.length > 1 && <ApprovalGraph nodes={nodes.map((n) => ({ label: n.label, state: n.state, text: n.text, by: n.by }))} />}
                        <ul className="sl-links">
                          {d.links.map((l) => {
                            const on = liveReviewLink(l);
                            const url = on ? l.url || knownLink(l) : null;
                            return (
                              <li key={`${l.id}-${l.expires_at}`} data-testid="link-line">
                                <Icon name="link" size={14} />
                                <span className="ev-dots">
                                  <strong data-quote>{l.audience ?? S.openGuest}</strong>
                                  {l.email && <span className="sl-mail" data-quote>{l.email}</span>}
                                  <span>{deliveryWord(l)}</span>
                                  {l.sla?.reminded_at && <span data-testid="reminded">{S.evReminded} <time data-quote className="num" {...fmtTime(l.sla.reminded_at)} /></span>}
                                </span>
                                {l.sla?.state === EV_DS.slaEscalated && nodes.length < 2 && <span className={`tag ${l.sla.state === EV_DS.slaEscalated ? 'sl-no' : 'sl-hold'}`} data-ds="sla" data-testid="sla">{l.sla.state}</span>}
                                <span className="grow" />
                                <ViewEmail sid={d.id} link={l} url={viewer ? null : url} />
                                {on && !viewer && !remindedLately(l) && nodes.find((n) => String(n.link_id) === String(l.id))?.owes && <Button size="sm" icon="send" title={S.evRemindTip} busy={chasing === String(l.id)} onClick={() => void remind(d.id, l)}>{S.evRemind}</Button>}
                                {on && <LinkActions url={viewer ? null : url} onCopy={() => { if (url && liveReviewLink(l)) void copy(url); }} onRevoke={viewer ? undefined : () => void revoke(d.id, l)} />}
                                <LinkSecurity l={l} toast={toast} reissue={!viewer && canReissue(d.links, l)} onReissued={(n) => replaceLink(d.id, l, n)} />
                              </li>
                            );
                          })}
                        </ul>
                      </div>
                      <ul className="sl-people">{trail.people.map((p) => person(p, d.id))}</ul>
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
