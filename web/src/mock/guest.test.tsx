import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { flow } from '../core/api.flow';
import { setLang } from '../core/strings';
import { viewOf } from '../core/screens/guest/parts';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const ready = () => waitFor(() => expect(document.querySelector('[data-testid="guest-body"]')).toBeTruthy(), { timeout: 3000 });
const text = () => document.body.textContent ?? '';
const primary = () => document.querySelectorAll('[data-primary]');

describe('guest page (mock api)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); });
  afterEach(cleanup);

  it('Carbon: packet body, DS strip, evidence with trust chips, one primary, no name', async () => {
    mount('/g/demo');
    await ready();
    expect(text()).toContain('Read-Only Scoped Review · Expires in 71h');
    expect(screen.getByTestId('page-title').textContent).toBe('FromHR, Hanoi Central BranchforRisk CommitteeCredit Director');
    expect(screen.getByText('Candidate 1 of 3')).toBeTruthy();
    expect(screen.getByTitle('Band A · Strong Criteria Match')).toBeTruthy();
    expect(screen.queryByText('PII Redacted Pre-Inference')).toBeNull();
    expect(screen.queryByText('RLS Context Verified')).toBeNull();
    expect(screen.getByTitle(/Parsed: 4\/4 pages \(11,420 chars\)/)).toBeTruthy();
    expect(document.querySelector('.gp-packet .two-col')).toBeTruthy();
    expect(primary().length).toBe(1);
    expect(primary()[0].textContent).toBe('Approve Candidate');
    expect(text()).not.toContain('Nguyen Thi Lan');
    expect(document.querySelector('a[href]')).toBeNull(); // no link into the app
  });

  it('a citation chip highlights the CV line', async () => {
    mount('/g/demo');
    await ready();
    fireEvent.click(document.querySelector('button.gp-cite[title="Page 1 · line 3"]') as HTMLElement);
    await waitFor(() => expect(document.querySelector('.gp-line.hit')?.getAttribute('data-line')).toBe('p1.L3'));
  });

  it('Decline needs 20 characters, saves, ticks the guide and moves to the next person', async () => {
    mount('/g/demo');
    await ready();
    fireEvent.click(screen.getByText('Decline'));
    const send = () => screen.getByText('Send').closest('button') as HTMLButtonElement;
    expect(send().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Why \(20\+ characters\)/), { target: { value: 'too short' } });
    expect(send().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Why \(20\+ characters\)/), { target: { value: 'No dated record of portfolio size' } });
    fireEvent.click(send());
    await waitFor(() => expect(screen.getByText('Candidate 2 of 3')).toBeTruthy());
    expect(screen.getByText('1 of 3 answered')).toBeTruthy();
    expect(within(document.querySelector('.gp-pips') as HTMLElement).getByText('Declined')).toBeTruthy();
    expect(localStorage.getItem('ats_guide_v2_default')).toContain('answer');
  });

  it('answers everyone, then offers Change', async () => {
    mount('/g/demo');
    await ready();
    for (const n of [1, 2, 3]) {
      fireEvent.click(primary()[0]);
      await waitFor(() => expect(text()).toContain(n < 3 ? `${n} of 3 answered` : 'All 3 answered'));
    }
    expect(primary().length).toBe(0);
    expect((document.querySelector('.gp-bar') as HTMLElement).textContent).toBe('All 3 answeredChange');
    expect(within(document.querySelector('.gp-pips') as HTMLElement).getAllByText('Approved').length).toBe(3);
    fireEvent.click(screen.getByText('Change'));
    expect(primary()[0].textContent).toBe('Approve Candidate');
  });

  it('15 must-haves: Missing first, met ones folded', async () => {
    mount('/g/demo15');
    await ready();
    const heads = [...document.querySelectorAll('.gp-group-h')].map((h) => h.textContent);
    expect(heads).toEqual(['Missing', 'Partial']);
    const groups = [...document.querySelectorAll('.gp-group')];
    expect(groups[0].querySelectorAll('.gp-cite').length).toBe(0); // nothing with evidence sits under Missing
    expect(groups[1].querySelectorAll('.gp-cite').length).toBe(2);
    expect(screen.getAllByTestId('musthave').length).toBe(6);
    fireEvent.click(screen.getByText('9 met'));
    expect(screen.getAllByTestId('musthave').length).toBe(15);
  });

  it('Band C approval asks why; a held-back person cannot be picked', async () => {
    mount('/g/demo-mixed');
    await ready();
    const pips = [...document.querySelectorAll<HTMLButtonElement>('.gp-pip')];
    expect(pips.length).toBe(5);
    expect(pips[4].disabled).toBe(true);
    expect(pips[4].textContent).toContain('Held back');
    fireEvent.click(pips[3]);
    // the line behind the met must-have failed the PII scan and was dropped: the row stays, without quote or citation
    const met = [...document.querySelectorAll('.crit-met')];
    expect(met.length).toBe(1);
    expect(met[0].querySelector('.gp-cite, .gp-crit-quote')).toBeNull();
    expect(screen.getByText(/5 yrs · 7 asked|\d+ yrs · 7 asked/)).toBeTruthy();
    fireEvent.click(primary()[0]);
    expect(screen.getByLabelText(/Why \(20\+ characters\)/)).toBeTruthy();
  });

  it('expired link and empty shortlist', async () => {
    mount('/g/expired');
    await waitFor(() => expect(screen.getByText('Link expired')).toBeTruthy(), { timeout: 3000 });
    expect(text()).toContain('Sent by');
    expect(primary().length).toBe(0);
    cleanup();
    mount('/g/demo-empty');
    await waitFor(() => expect(screen.getByText('No one on this shortlist')).toBeTruthy(), { timeout: 3000 });
  });

  it('Silico: split body, anonymised rail, no vendor words, no dollar sign', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    mount('/g/demo');
    await ready();
    expect(document.querySelector('.gp-split [data-testid="list"]')).toBeTruthy();
    expect(screen.getAllByTestId('row').length).toBe(3);
    expect(screen.getByTestId('page-title').textContent).toBe('FromSilico TalentforClient leadSenior Go/K8s Engineers');
    expect(document.querySelector('[data-ds="codility"], [data-ds="english"]')).toBeNull(); // the API sends no score and no level: no pills
    expect(screen.getAllByText('Bench').length).toBe(2); // list row and profile head
    expect(document.querySelectorAll('[data-testid="row"] .gp-pill').length).toBe(2); // the locked engineer has no availability
    expect(primary()[0].textContent).toBe('Request Interview');
    expect(text()).toContain('Silico Talent Platform');
    expect(text()).not.toMatch(/Pragmati|TalentFlow|HCM|\$/);
    fireEvent.click(screen.getByText('Pass'));
    expect(screen.getByPlaceholderText('1-line tech reason')).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText('1-line tech reason'), { target: { value: 'No Kubernetes in production' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(within(document.querySelector('[data-testid="list"]') as HTMLElement).getByText('Passed')).toBeTruthy());
  });

  it('Silico: the quality pills show only when the payload carries them', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    mount('/g/demo-signals');
    await ready();
    expect(screen.getByText('Codility: 92/100 (PASS)')).toBeTruthy();
    expect(screen.getByText('English: C1 Client-Ready')).toBeTruthy();
  });

  it('a failed save shows Answer not saved and Retry sends it again', async () => {
    const spy = vi.spyOn(api, 'guestAnswer').mockRejectedValueOnce(Object.assign(new Error('boom'), { status: 500 }));
    mount('/g/demo');
    await ready();
    fireEvent.click(primary()[0]);
    await waitFor(() => expect(screen.getByText('Answer not saved')).toBeTruthy());
    expect(text()).not.toContain('1 of 3 answered');
    fireEvent.click(screen.getByText('Retry'));
    await waitFor(() => expect(screen.getByText('1 of 3 answered')).toBeTruthy());
    expect(spy).toHaveBeenCalledTimes(2);
    spy.mockRestore();
  });

  it('a reopened hold needs a fresh decision, saved as a revision without exposing the note', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: true, recipients: cfg.guest.reviewers ?? [] });
    const token = String(sent.links[1].token);
    const ref = (await api.guest(token)).profiles[0].ref;
    await api.guestAnswer(token, ref, 'Request Changes / Hold', 'Check dates');
    const person = (await flow.shortlist(sl.id)).items[0];
    await flow.askAgain(sl.id, String(person.alias), 'Risk Committee', 'Private note');
    const spy = vi.spyOn(api, 'guestAnswer');
    try {
      mount('/g/' + token);
      await ready();
      expect(text()).toContain('Asked again');
      expect(text()).toContain('0 of 1 answered');
      expect(text()).not.toMatch(/Private note|Check dates|All 1 answered/);
      fireEvent.click(primary()[0]);
      await screen.findByText('All 1 answered');
      expect(spy).toHaveBeenCalledTimes(1);
      expect(spy).toHaveBeenCalledWith(token, ref, 'Approve Candidate', '', true);
      expect(text()).not.toContain('Asked again');
    } finally { spy.mockRestore(); }
  });

  it('withdrawal while reviewing refreshes once and moves to the remaining person', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-02']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: true, recipients: cfg.guest.reviewers ?? [] });
    const token = String(sent.links[1].token);
    mount('/g/' + token);
    await ready();
    const person = (await flow.shortlist(sl.id)).items[0];
    await flow.move(Number(person.submittal_id), 'WITHDRAWN', 'Candidate withdrew');
    const spy = vi.spyOn(api, 'guestAnswer');
    try {
      fireEvent.click(primary()[0]);
      await screen.findByText('Withdrawn');
      expect(spy).toHaveBeenCalledTimes(1);
      expect(text()).toContain('0 of 1 answered');
      expect(text()).not.toMatch(/Answer not saved|Retry/);
      fireEvent.click(primary()[0]);
      await screen.findByText('All 1 answered');
    } finally { spy.mockRestore(); }
  });

  it('returning to a finished review shows a changed offer and requests a new decision', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: true, recipients: cfg.guest.reviewers ?? [] });
    const token = String(sent.links[1].token);
    const ref = (await api.guest(token)).profiles[0].ref;
    for (const link of sent.links) await api.guestAnswer(String(link.token), ref, 'Approve Candidate', '');
    mount('/g/' + token);
    await ready();
    expect(text()).toContain('All 1 answered');
    const sub = Number((await flow.shortlist(sl.id)).items[0].submittal_id);
    await flow.move(sub, 'INTERVIEW_FINAL', undefined, { interview: { at: '2026-12-21T02:30:00.000Z' } });
    await flow.move(sub, 'OFFER_ACCEPTED', undefined, { offer: { amount: 42_000_000 } });
    await flow.editOffer(sub, 44_000_000);
    fireEvent(window, new Event('focus'));
    await screen.findByText('Offer changed');
    expect(text()).toContain('0 of 1 answered');
    expect(text()).not.toMatch(/Approved|44,000,000|44000000/);
    fireEvent.click(primary()[0]);
    await screen.findByText('All 1 answered');
    expect((await flow.shortlist(sl.id)).items[0].frozen).toBe(false);
  }, 10000);

  it('Hold on Carbon takes a one-line reason; the feedback card keeps it', async () => {
    mount('/g/demo');
    await ready();
    fireEvent.click(screen.getByText('Request Changes / Hold'));
    fireEvent.change(screen.getByPlaceholderText('Reason, one line'), { target: { value: 'Confirm the portfolio dates' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('1 of 3 answered')).toBeTruthy());
    fireEvent.click(document.querySelectorAll<HTMLButtonElement>('.gp-pip')[0]);
    expect(screen.getByText('Feedback')).toBeTruthy();
    expect(screen.getByText('Confirm the portfolio dates')).toBeTruthy();
    expect(screen.getByText('Change')).toBeTruthy();
  });

  it('Vietnamese copy, DS literals stay English', async () => {
    setLang('vi');
    try {
      mount('/g/demo');
      await ready();
      expect(screen.getByText('Từ')).toBeTruthy();
      expect(screen.getByText('Đã trả lời 0 trên 3')).toBeTruthy();
      expect(screen.getByTitle('Band A · Strong Criteria Match')).toBeTruthy();
      expect(primary()[0].textContent).toBe('Approve Candidate');
    } finally { setLang('en'); }
  });

  it('a payload without the v2 fields still reads: quotes become the list, counts come from the reason', () => {
    const v = viewOf({ ref: 'Candidate #01', score: 71, band: 'B', reason: '71 · B · 3/5 must-haves', removed: {}, residual_pii_scan: 'PASS',
      evidence: [{ part: 'must_haves', points: 30, max: 50, detail: '', evidence: [{ line_id: 'p1.L2', quote: 'Led credit analysis.' }] }, { part: 'years', points: 16, max: 20, detail: '', evidence: [{ line_id: 'p1.L2', quote: 'Led credit analysis.' }] }] });
    expect([v.met, v.total, v.must.length, v.lines.length]).toEqual([3, 5, 1, 1]);
    expect(v.facts.map((f) => `${f.label} ${f.value}`)).toEqual(['Years 16 of 20']);
  });

  it('same DOM outside the body on both tenants', async () => {
    const shape = (el: Element): unknown => [el.tagName, [...el.children].filter((c) => c.tagName !== 'svg' && (c as HTMLElement).dataset.testid !== 'guest-body').map(shape)];
    mount('/g/demo');
    await ready();
    const carbon = JSON.stringify(shape(document.querySelector('.gp') as Element));
    cleanup();
    localStorage.setItem('mock_tenant', 'silico');
    mount('/g/demo');
    await ready();
    expect(JSON.stringify(shape(document.querySelector('.gp') as Element))).toBe(carbon);
  });
});
