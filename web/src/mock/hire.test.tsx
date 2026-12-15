// Hire steps on Shortlists (contract T): waiting, ask again, interview, offer with the salary-edit freeze, Silico without money. Mock api.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { flow } from '../core/api.flow';
import * as hire from '../core/strings/hire';
import { ictInstant, nextWorkday } from '../core/screens/shortlist/HireSteps';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const IV = { interview: { at: '2026-12-21T02:30:00.000Z' } };

describe('hire strings', () => {
  it('vi carries every en key; buttons ≤ 3 words, statuses ≤ 6, no full stop', () => {
    expect(Object.keys(hire.vi).sort()).toEqual(Object.keys(hire.en).sort());
    const texts = Object.values(hire.en).map((v) => (typeof v === 'function' ? (v as (...a: string[]) => string)('X', 'Y', 'Z') : v));
    for (const t of texts) { expect(t.split(/\s+/).length, t).toBeLessThanOrEqual(6); expect(t, t).not.toMatch(/[a-z]{3,}\.$/); }
    for (const b of [hire.en.askAgain, hire.en.setInterview, hire.en.offerAccepted, hire.en.save, hire.en.send]) expect(b.split(' ').length).toBeLessThanOrEqual(3);
  });
  it('the interview is prefilled for the next working day at 09:00', () => {
    expect(nextWorkday(new Date('2026-12-18T15:00:00+07:00'))).toBe('2026-12-21T09:00'); // Friday → Monday
    expect(nextWorkday(new Date('2026-12-15T15:00:00+07:00'))).toBe('2026-12-16T09:00');
    expect(nextWorkday(new Date('2026-12-16T00:30:00+07:00'))).toBe('2026-12-17T09:00'); // already the 16th in Vietnam, still the 15th in UTC
    expect(ictInstant('2026-12-21T09:00')).toBe('2026-12-21T02:00:00.000Z'); // typed as ICT in any browser zone
  });
});

describe('hire steps (mock)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter'); });
  afterEach(cleanup);

  async function approvedCarbon() {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    for (const l of sent.links) await api.guestAnswer(String(l.token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    const it = (await flow.shortlist(sl.id)).items[0];
    return { sl, sent, sub: it.submittal_id as number };
  }

  it('Carbon: offer amount, the budget cap, the salary-edit freeze and its masking', async () => {
    const { sl, sent, sub } = await approvedCarbon();
    await flow.move(sub, 'INTERVIEW_FINAL', undefined, IV);
    // contract X2: the budget port's limit beside the amount field, before anything is typed; the refusal says it too
    expect((await flow.shortlist(sl.id)).offer_max).toEqual({ amount: 46_000_000, currency: 'VND' });
    mount(`/shortlist?job=job-1`);
    const step = await screen.findByTestId('offer-max', {}, { timeout: 3000 });
    expect(step.textContent).toBe('Max 46,000,000 ₫');
    cleanup();
    await expect(flow.move(sub, 'OFFER_ACCEPTED', undefined, { offer: { amount: 46_000_001 } })).rejects.toMatchObject({ status: 409, message: expect.stringContaining('"max":{"amount":46000000') });
    await expect(flow.move(sub, 'OFFER_ACCEPTED', undefined, { offer: { amount: 99_000_000 } })).rejects.toMatchObject({ status: 409 });
    const r = await flow.move(sub, 'OFFER_ACCEPTED', undefined, { offer: { amount: 42_000_000 } });
    expect(r.offer).toMatchObject({ amount: 42_000_000, currency: 'VND' });
    const ed = await flow.editOffer(sub, 44_000_000);
    expect(ed).toMatchObject({ changed: true, relocked: 'Risk Committee', frozen: true, waiting: ['Risk Committee'] });
    await expect(flow.move(sub, 'PLACED')).rejects.toMatchObject({ status: 409 });
    mount(`/shortlist?job=job-1`);
    const person = (await screen.findAllByTestId('person', {}, { timeout: 3000 }))[0];
    expect(within(person).getByTestId('waiting').textContent).toBe('Waiting: Risk Committee');
    expect(within(person).getByTestId('step-facts').textContent).toContain('Offer 44,000,000 VND/month');
    expect(within(person).getAllByTestId('decision')[1].textContent).toContain('Offer changed');
    expect(within(person).getAllByText('Offer changed').length).toBe(1); // the fact shows once
    expect(within(person).queryByRole('button', { name: /Mark placed/ })).toBeNull();
    // Risk approves again on the same link: the freeze lifts and Mark placed is back
    await api.guestAnswer(String(sent.links[1].token), 'Nguyen Thi Lan', 'Approve Candidate', '', true);
    cleanup(); mount(`/shortlist?job=job-1`);
    const again = (await screen.findAllByTestId('person', {}, { timeout: 3000 }))[0];
    await waitFor(() => expect(within(again).getByRole('button', { name: /Mark placed/ })).toBeTruthy());
    expect(within(again).queryByTestId('waiting')).toBeNull();
    // a role that may not see salary gets the fact, not the number
    await api.setRole('branch_manager');
    expect((await flow.shortlist(sl.id)).items[0].offer).toEqual({ start_date: null, amount_hidden: true });
    expect((await flow.shortlist(sl.id)).offer_max).toBeNull();  // no limit for a role that may not see amounts
    await api.setRole('recruiter');
  }, 20000);

  it('Carbon: the reviewer page shows a reopened answer as owed, with one fact, and takes the new answer (contract X1)', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    const ref = (await api.guest(String(sent.links[0].token))).profiles[0].ref;  // the alias the reviewer page answers with
    for (const l of sent.links) await api.guestAnswer(String(l.token), ref, 'Approve Candidate', '');
    const sub = (await flow.shortlist(sl.id)).items[0].submittal_id as number;
    await flow.move(sub, 'INTERVIEW_FINAL', undefined, IV);
    await flow.move(sub, 'OFFER_ACCEPTED', undefined, { offer: { amount: 42_000_000 } });
    await flow.editOffer(sub, 44_000_000);
    const risk = String(sent.links[1].token);
    const g = await api.guest(risk);
    expect(g.profiles[0].answer).toBeNull();
    expect(g.profiles[0].reopened).toEqual({ kind: 'offer_changed' });
    expect(JSON.stringify(g)).not.toMatch(/44[,.]?000[,.]?000/);
    expect((await api.guest(String(sent.links[0].token))).profiles[0].reopened).toBeUndefined();  // only Risk reopens
    mount(`/g/${risk}`);
    expect((await screen.findByTestId('reopened', {}, { timeout: 3000 })).textContent).toBe('Offer changed');
    expect(screen.getByText('0 of 1 answered')).toBeTruthy();
    expect(screen.getByText('Approve Candidate', { selector: 'button *' })).toBeTruthy();
    await expect(api.guestAnswer(risk, ref, 'Approve Candidate', '')).resolves.toMatchObject({ ok: true, revised: false });
    expect((await flow.shortlist(sl.id)).items[0].frozen).toBe(false);
  }, 20000);

  it('Carbon: a hold gets Ask again with a note; the line reads Asked again', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    await api.guestAnswer(String(sent.links[0].token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    await api.guestAnswer(String(sent.links[1].token), 'Nguyen Thi Lan', 'Request Changes / Hold', 'Need the loan book');
    mount(`/shortlist?job=job-1`);
    const person = (await screen.findAllByTestId('person', {}, { timeout: 3000 }))[0];
    expect(within(person).queryByTestId('step')).toBeNull();
    const risk = within(person).getAllByTestId('decision')[1];
    fireEvent.click(within(risk).getByText('Ask again'));
    fireEvent.change(within(person).getByLabelText('Note for Risk Committee'), { target: { value: 'Loan book attached' } });
    fireEvent.click(within(within(person).getByTestId('ask-again')).getByText('Send'));
    await waitFor(() => expect(within(screen.getAllByTestId('person')[0]).getByTestId('waiting').textContent).toBe('Waiting: Risk Committee'), { timeout: 3000 });
    const line = within(screen.getAllByTestId('person')[0]).getAllByTestId('decision')[1];
    expect(line.textContent).toContain('Asked again');
    expect(line.textContent).toContain('Loan book attached');
  }, 15000);

  it('the sent dialog names where the answers land', async () => {
    mount('/shortlist');
    await screen.findByTestId('not-sent', {}, { timeout: 3000 }).catch(() => null);
    const sl = await api.createShortlist('job-1', ['cv-01']);
    cleanup(); mount('/shortlist');
    fireEvent.click(await screen.findByText(/^Send to Risk \(1\)$/, {}, { timeout: 4000 }));
    const send = await screen.findByText('Send link', {}, { timeout: 4000 });
    await waitFor(() => expect((send.closest('button') as HTMLButtonElement).disabled).toBe(false), { timeout: 4000 });
    fireEvent.click(send);
    const line = await screen.findByTestId('answers-in', {}, { timeout: 4000 });
    expect(line.textContent).toBe('Answers in Shortlists & Review Links');
    expect(within(line).getByRole('link').getAttribute('href')).toBe(`/shortlist?job=${(await flow.shortlist(sl.id)).job_id}`);
  }, 20000);
});

describe('hire steps, Silico (mock)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'silico'); await api.reset(); await api.setRole('recruiter'); });
  afterEach(cleanup);

  it('the offer takes a start date; no amount, no currency on screen', async () => {
    mount('/shortlist?job=job-seed');
    const people = await screen.findAllByTestId('person', {}, { timeout: 3000 });
    expect(within(people[1]).getByTestId('waiting').textContent).toBe('Waiting: Client lead');
    fireEvent.click(within(people[0]).getByText('Set interview'));
    await waitFor(() => expect(within(screen.getAllByTestId('person')[0]).getByLabelText('Start date')).toBeTruthy(), { timeout: 3000 });
    const p0 = screen.getAllByTestId('person')[0];
    expect(within(p0).queryByLabelText(/VND|Offer,/)).toBeNull();
    fireEvent.click(within(p0).getByText('Offer accepted', { selector: 'button, button *' }));
    await waitFor(() => expect(within(screen.getAllByTestId('person')[0]).getByTestId('step-facts').textContent).toMatch(/Start \d\d \w{3} \d{4}/), { timeout: 3000 });
    expect(document.body.textContent).not.toMatch(/VND|\$/);
    const sub = (await flow.shortlists(true)).find((s) => s.job_id === 'job-seed');
    const it = (await flow.shortlist(String(sub?.id))).items[0];
    await expect(flow.editOffer(it.submittal_id as number, 5000)).rejects.toMatchObject({ status: 404 });
  }, 20000);
});
