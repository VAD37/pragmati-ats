// Hire steps on a Shortlists person line (contract T): the step row (interview time, offer), the step facts with the
// offer edit (salary-edit freeze), and `Ask again` on a reviewer's hold. Data: docs/ux/v2-api.md "Hire steps".
import { useState } from 'react';
import type { FlowItem } from '../../types.flow';
import type { TenantConfig } from '../../types';
import { Button } from '../../components/ui';
import { fmtTime } from '../../util';
import { S } from '../../strings';
import { HIRE } from '../../strings/hire';

// Every time in the app reads in ICT (fmtTime), so the fields are read in ICT too, whatever zone the browser is in.
const ictPlus = (now: Date, days: number) => new Date(now.getTime() + 7 * 3_600_000 + days * 86_400_000);  // its UTC fields hold the ICT date
const day = (d: Date) => d.toISOString().slice(0, 10);
/** Next working day, 09:00 ICT, as a datetime-local value. */
export function nextWorkday(now = new Date()): string {
  let n = 1;
  while ([0, 6].includes(ictPlus(now, n).getUTCDay())) n += 1;
  return `${day(ictPlus(now, n))}T09:00`;
}
export const inTwoWeeks = (now = new Date()): string => day(ictPlus(now, 14));
/** A datetime-local value typed as ICT, as an ISO instant. */
export const ictInstant = (v: string): string => new Date(`${v.slice(0, 16)}:00+07:00`).toISOString();
/** 42000000 → "42,000,000". */
export const fmtAmount = (n: number): string => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const fmtDay = (iso: string): string => { const t = fmtTime(`${iso}T12:00:00Z`).text; return t.split(',')[0]; };

type Offer = NonNullable<TenantConfig['hire_steps']>['offer'];
/** The highest offer the budget port accepts (contract X2): null for roles that may not see amounts. */
export type OfferMax = { amount: number; currency: string } | null | undefined;
const curSign = (c: string): string => (c === 'VND' ? '₫' : c);
/** `Max 46,000,000 ₫` beside the amount field; the error tone after the port refused an amount. */
function MaxHint({ max, over }: { max: OfferMax; over: boolean }) {
  if (!max) return null;
  return <span className={`num sl-offer-max${over ? ' sl-offer-over' : ''}`} data-testid="offer-max" role={over ? 'alert' : undefined}>{HIRE.maxOffer(fmtAmount(max.amount), curSign(max.currency))}</span>;
}
export interface StepSend { interview?: { at: string; place?: string }; offer?: { amount?: number; start_date?: string } }

/** The inline row for the next step that takes data: the interview (any tenant), the offer (amount or start date, from config). */
export function StepRow({ it, offer, busy, onSend, max, over = false }: { it: FlowItem; offer: Offer | undefined; busy: boolean; onSend: (b: StepSend) => void; max?: OfferMax; over?: boolean }) {
  const [at, setAt] = useState(nextWorkday);
  const [place, setPlace] = useState('');
  const [amount, setAmount] = useState('');
  const [start, setStart] = useState(() => (offer?.field === 'amount' ? '' : inTwoWeeks()));
  if (it.next_status === 'INTERVIEW_FINAL') {
    return (
      <form className="sl-reject sl-step" data-testid="step" onSubmit={(e) => { e.preventDefault(); if (at) onSend({ interview: { at: ictInstant(at), ...(place.trim() ? { place: place.trim() } : {}) } }); }}>
        <input className="input" type="datetime-local" required aria-label={HIRE.interviewTime} title={HIRE.interviewTime} value={at} onChange={(e) => setAt(e.target.value)} />
        <input className="input" maxLength={120} aria-label={HIRE.place} placeholder={HIRE.place} value={place} onChange={(e) => setPlace(e.target.value)} />
        <Button size="sm" icon="clock" type="submit" busy={busy} disabled={!at}>{HIRE.setInterview}</Button>
      </form>
    );
  }
  if (it.next_status === 'OFFER_ACCEPTED') {
    const money = offer?.field === 'amount';
    const n = Number(amount.replace(/[^\d]/g, ''));
    const ok = money ? n > 0 : !!start;
    return (
      <form className="sl-reject sl-step" data-testid="step" onSubmit={(e) => { e.preventDefault(); if (ok) onSend({ offer: { ...(money ? { amount: n } : {}), ...(start ? { start_date: start } : {}) } }); }}>
        {money && <input className="input num" inputMode="numeric" required aria-label={HIRE.offerAmount(offer?.currency ?? '', HIRE.month)} placeholder={HIRE.offerAmount(offer?.currency ?? '', HIRE.month)}
          value={amount ? fmtAmount(n) : ''} onChange={(e) => setAmount(e.target.value)} />}
        {money && <MaxHint max={max} over={over} />}
        <input className="input" type="date" required={!money} aria-label={HIRE.startDate} title={HIRE.startDate} value={start} onChange={(e) => setStart(e.target.value)} />
        <Button size="sm" icon="check" type="submit" busy={busy} disabled={!ok}>{HIRE.offerAccepted}</Button>
      </form>
    );
  }
  return null;
}

/** One facts line: interview time and place, the offer (amount only when the API sent it), the start date; the offer edit where the offer takes an amount. */
export function StepFacts({ it, canEdit, busy, onEdit, max, over = false }: { it: FlowItem; canEdit: boolean; busy: boolean; onEdit: (amount: number) => Promise<boolean>; max?: OfferMax; over?: boolean }) {
  const [edit, setEdit] = useState<string | null>(null);
  const iv = it.interview; const off = it.offer;
  if (!iv && !off) return null;
  const n = Number((edit ?? '').replace(/[^\d]/g, ''));
  const amountShown = off?.amount != null;
  return (
    <div className="ev-dots sl-step-facts" data-testid="step-facts">
      {iv && <span>{HIRE.factInterview('')}<time data-quote className="num" {...fmtTime(iv.at)} /></span>}
      {iv?.place && <span data-quote>{iv.place}</span>}
      {amountShown && <span className="num" data-quote>{HIRE.factOffer(fmtAmount(off.amount as number), off.currency ?? '', HIRE.month)}</span>}
      {off?.amount_hidden && <span>{HIRE.offerSet}</span>}
      {off?.start_date && <span>{HIRE.factStart('')}<span data-quote className="num">{fmtDay(off.start_date)}</span></span>}
      {canEdit && amountShown && edit === null && <Button variant="icon" size="sm" icon="sliders" title={HIRE.editOffer} onClick={() => setEdit(String(off.amount))} />}
      {edit !== null && (
        <form className="sl-reject sl-step" data-testid="offer-edit" onSubmit={(e) => { e.preventDefault(); if (n > 0) void onEdit(n).then((done) => { if (done) setEdit(null); }); }}>
          <input className="input num" inputMode="numeric" autoFocus aria-label={HIRE.editOffer} value={edit ? fmtAmount(n) : ''} onChange={(e) => setEdit(e.target.value)} />
          <MaxHint max={max} over={over} />
          <Button size="sm" type="submit" busy={busy} disabled={!(n > 0)}>{HIRE.save}</Button>
          <Button size="sm" variant="ghost" onClick={() => setEdit(null)}>{S.cancel}</Button>
        </form>
      )}
    </div>
  );
}

/** `Ask again` on a reviewer's hold: one inline note, then the answer is reopened and the reviewer gets the note by mail. */
export function AskAgain({ audience, onSend }: { audience: string; onSend: (note: string) => Promise<boolean> }) {
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (note === null) return <Button size="sm" icon="send" title={HIRE.askAgainTip} onClick={() => setNote('')}>{HIRE.askAgain}</Button>;
  return (
    <form className="sl-reject" data-testid="ask-again" onSubmit={(e) => { e.preventDefault(); if (!note.trim()) return; setBusy(true); void onSend(note.trim()).then((done) => { setBusy(false); if (done) setNote(null); }); }}>
      <input className="input" autoFocus required maxLength={200} aria-label={HIRE.noteFor(audience)} placeholder={HIRE.noteFor(audience)} value={note} onChange={(e) => setNote(e.target.value)} />
      <Button size="sm" icon="send" type="submit" busy={busy} disabled={!note.trim()}>{HIRE.send}</Button>
      <Button size="sm" variant="ghost" onClick={() => setNote(null)}>{S.cancel}</Button>
    </form>
  );
}
