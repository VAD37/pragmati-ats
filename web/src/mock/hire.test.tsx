// Hire steps on Shortlists (contract T): waiting, ask again, interview, offer with the salary-edit freeze, Silico without money. Mock api.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { flow } from '../core/api.flow';
import { detailQueue, shortlistOrder } from '../core/screens/ShortlistPage';
import type { ShortlistSummary } from '../core/types.flow';
import * as hire from '../core/strings/hire';
import { ictInstant, nextWorkday } from '../core/screens/shortlist/HireSteps';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const IV = { interview: { at: '2026-12-21T02:30:00.000Z' } };

describe('review selection', () => {
  const row = (id: string, day: number, job = 'job', sent = false): ShortlistSummary => {
    const at = new Date(2026, 11, day).toISOString();
    return { id, job_id: job, job_title: job, n_items: 1, decided: 0, answered: 0, placed: 0, links: [], created_at: at, sent_at: sent ? at : null };
  };

  it('keeps a cleared draft empty without hiding another job', () => {
    const drafts = [row('first', 1), { ...row('empty', 3), n_items: 0 }];
    expect(shortlistOrder(drafts).unsent).toBeUndefined();
    expect(shortlistOrder([...drafts, row('other', 2, 'other')]).unsent?.id).toBe('other');
  });

  it('always refreshes an open review beyond the preloaded rows', () => {
    const rows = Array.from({ length: 15 }, (_, i) => row(String(i), i + 1, 'job', true));
    const seen = Object.fromEntries(rows.map((r) => [r.id, JSON.stringify(r)]));
    expect(detailQueue(rows, '1', seen)).toEqual([rows[1]]);
    expect(shortlistOrder(rows).sent[0].id).toBe('14');
  });
});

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
    await api.setRole('recruiter');
  }, 20000);

  it('an older approval links to the current review without offering another step', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const body = { expiry_hours: 72 as const, blind: false, recipients: cfg.guest.reviewers ?? [] };
    const approved = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(approved.id, body);
    for (const l of sent.links) await api.guestAnswer(String(l.token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    await flow.send(sl.id, body);
    mount('/shortlist');
    const reviews = await screen.findAllByTestId('row', {}, { timeout: 3000 });
    fireEvent.click(reviews[1]);
    const current = await screen.findByText('Open current review');
    expect(screen.queryByTestId('step')).toBeNull();
    fireEvent.click(current);
    expect((await screen.findByTestId('waiting')).textContent).toContain('Risk Committee');
  }, 15000);

  it('Carbon: a revoked, unanswered Risk review still counts as pending', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    await api.guestAnswer(String(sent.links[0].token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    await flow.revoke(sent.links[1].id);
    expect((await flow.shortlists()).find((s) => s.id === sl.id)).toMatchObject({ n_items: 1, decided: 0 });
    mount('/shortlist?job=job-1');
    const first = within((await screen.findAllByTestId('person', {}, { timeout: 3000 }))[0]);
    expect(first.getByTestId('waiting').textContent).toBe('Waiting: Risk Committee');
    expect(first.queryByTestId('step')).toBeNull();
  }, 15000);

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
    const send = await screen.findByText('Create links', {}, { timeout: 4000 });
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

  it('records a withdrawal with a reason, preserving the request and other engineer', async () => {
    mount('/shortlist?job=job-seed');
    const people = await screen.findAllByTestId('person', {}, { timeout: 3000 });
    const first = within(people[0]);
    expect(first.getByText('Interview requested')).toBeTruthy();
    expect(first.getByText('Booking reserves this engineer')).toBeTruthy();
    fireEvent.click(first.getByText('Book final interview'));
    await first.findByText('Reserved for this pod');
    fireEvent.click(first.getByText('Withdraw…'));
    const form = within(first.getByTestId('withdraw'));
    const submit = form.getByRole('button', { name: 'Withdraw submission' }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    fireEvent.change(form.getByRole('textbox'), { target: { value: 'Project paused' } });
    fireEvent.click(submit);
    expect((await first.findByTestId('exit-line')).textContent).toContain('WithdrawnProject paused');
    expect(first.queryByTestId('step')).toBeNull();
    expect(first.queryByText('Reserved for this pod')).toBeNull();
    expect(within(people[1]).getByTestId('waiting').textContent).toBe('Waiting: Client lead');
  }, 15000);

  it('the offer takes a start date; no amount, no currency on screen', async () => {
    mount('/shortlist?job=job-seed');
    const people = await screen.findAllByTestId('person', {}, { timeout: 3000 });
    expect(within(people[1]).getByTestId('waiting').textContent).toBe('Waiting: Client lead');
    fireEvent.click(within(people[0]).getByText('Book final interview'));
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
