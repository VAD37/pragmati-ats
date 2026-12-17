// Evidence group (E): pane, send modal, Shortlists with the decision log and the next step. Mock api.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { flow } from '../core/api.flow';
import { decisionTrail } from '../core/screens/ShortlistPage';
import type { FlowShortlist } from '../core/types.flow';
import * as evidence from '../core/strings/evidence';
import { mockSetMustCount } from './index';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

describe('evidence group strings', () => {
  it('vi carries every en key, translated', () => {
    expect(Object.keys(evidence.vi).sort()).toEqual(Object.keys(evidence.en).sort());
    expect(evidence.vi.addToShortlist).not.toBe(evidence.en.addToShortlist);
    expect(evidence.vi.sendLink).toMatch(/[ửê]/);
  });
  it('no en string runs past 8 words or ends in a full stop', () => {
    const texts = Object.values(evidence.en).flatMap((v) => (typeof v === 'string' ? [v] : Array.isArray(v) ? v : []));
    for (const t of texts) { expect(t.split(/\s+/).length, t).toBeLessThanOrEqual(8); expect(t, t).not.toMatch(/[a-z]{3,}\.$/); }
  });
});

describe('flow api (mock)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter'); });

  it('tenant config names the reviewers; one link per reviewer; answers land per reviewer; decided when all answered', async () => {
    const cfg = await api.tenant();
    expect(cfg.guest.reviewers?.map((r) => r.audience)).toEqual(['Branch Manager', 'Risk Committee']);
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-02']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    expect(sent.links.map((l) => l.audience)).toEqual(['Branch Manager', 'Risk Committee']);
    expect(sent.links.every((l) => l.token && l.delivery?.status === 'sent')).toBe(true);
    expect(sent.submittals?.every((s) => s.status === 'SUBMITTED')).toBe(true);
    const [bm, rc] = sent.links;
    expect((await api.guest(String(bm.token)) as unknown as { audience: string }).audience).toBe('Branch Manager');
    await api.guestAnswer(String(bm.token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    let d = await flow.shortlist(sl.id);
    expect(d.links.every((l) => l.url === null && l.token === null)).toBe(true);
    const lan = () => d.items.find((i) => i.cv_id === 'cv-01');
    expect(lan()?.decisions?.map((x) => x.action)).toEqual(['Approve Candidate', null]);
    expect(lan()?.decided).toBe(false);
    await api.guestAnswer(String(rc.token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    d = await flow.shortlist(sl.id);
    expect(lan()?.decided).toBe(true);
    expect(lan()?.next_status).toBe('INTERVIEW_FINAL');
    const sum = (await flow.shortlists()).find((s) => s.id === sl.id);
    expect(sum).toMatchObject({ n_items: 2, answered: 1, decided: 1, placed: 0 });
    await expect(flow.move(lan()?.submittal_id as number, 'INTERVIEW_FINAL')).rejects.toMatchObject({ status: 400 }); // the interview takes a time
    const moved = await flow.move(lan()?.submittal_id as number, 'INTERVIEW_FINAL', undefined, { interview: { at: '2026-12-21T02:30:00.000Z' } });
    expect(moved).toMatchObject({ status: 'INTERVIEW_FINAL', next_status: 'OFFER_ACCEPTED', interview: { at: '2026-12-21T02:30:00.000Z', place: null } });
    await expect(flow.move(lan()?.submittal_id as number, 'PLACED')).rejects.toMatchObject({ status: 409 });
    // the order lives in the API too: the second person waits for Risk Committee
    const tuan = d.items.find((i) => i.cv_id === 'cv-02');
    await expect(flow.move(tuan?.submittal_id as number, 'INTERVIEW_FINAL', undefined, { interview: { at: '2026-12-21T02:30:00.000Z' } })).rejects.toMatchObject({ status: 409 });
  });

  it('links and answers are kept in localStorage for the guest tab; reset clears them', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    const stored = () => JSON.parse(localStorage.getItem('mock_flow_v1_default') ?? '{}') as { links?: Record<string, unknown>; decisions?: Record<string, unknown> };
    expect(Object.keys(stored().links ?? {})).toContain(String(sent.links[0].token));
    await api.guestAnswer(String(sent.links[0].token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    expect(Object.keys(stored().decisions ?? {})).toContain(String(sent.links[0].id));
    await api.reset();
    expect(Object.keys(stored().links ?? {})).not.toContain(String(sent.links[0].token));
  });

  it('a send without a usable email is refused', async () => {
    const sl = await api.createShortlist('job-1', ['cv-01']);
    await expect(flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: [{ audience: 'Risk Committee', email: 'nope' }] })).rejects.toMatchObject({ status: 400 });
  });
});

describe('evidence group screens (mock)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); mockSetMustCount(0); await api.reset(); await api.setRole('recruiter'); });
  afterEach(cleanup);

  it('pane: one primary in the footer toggles the shortlist; missing must-haves come first', async () => {
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Le Hoang Nam', {}, { timeout: 3000 }));
    const pane = await screen.findByTestId('evidence');
    await within(pane).findByTitle(/Partial Match — Verify Gaps/);
    expect(within(pane).queryByText('RLS Context Verified')).toBeNull();
    const items = within(pane).getAllByTestId('musthave');
    expect(items[0].className).toContain('crit-miss');
    expect(items.map((i) => i.getAttribute('data-group')).filter(Boolean)).toEqual(['Missing', 'Partly met', 'Met']);
    expect(pane.querySelectorAll('[data-primary]').length).toBe(1);
    fireEvent.click(within(pane).getByText('Add to shortlist'));
    await within(pane).findByText('On shortlist');
    expect((screen.getByLabelText('Shortlist Le Hoang Nam') as HTMLInputElement).checked).toBe(true);
  });

  it('pane: 15 must-haves keep one line each and a met group that can fold', async () => {
    mockSetMustCount(15);
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 }));
    const pane = await screen.findByTestId('evidence');
    await waitFor(() => expect(within(pane).getAllByTestId('musthave').length).toBe(15));
    fireEvent.click(within(pane).getByText('11 met'));
    expect(within(pane).getAllByTestId('musthave').length).toBe(4);
  });

  it('opens the comparison from the score and keeps the second reasons visible', async () => {
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 }));
    const pane = within(await screen.findByTestId('evidence'));
    const compare = await pane.findByRole('button', { name: 'Compare scores' });
    expect(pane.getByText('96%')).toBeTruthy();
    expect(pane.getByText('2nd 78%')).toBeTruthy();
    fireEvent.click(compare);
    const header = within(pane.getByTestId('second-section')).getByRole('button', { name: /Second AI check/ });
    expect(header.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(header);
    const changed = within(pane.getAllByTestId('second-reason')[0]);
    expect(changed.getByText('Basel II / III')).toBeTruthy();
    expect(changed.getByText('First: Met')).toBeTruthy();
    expect(changed.getByText('Second: Partly met')).toBeTruthy();
    fireEvent.click(compare);
    expect(header.getAttribute('aria-expanded')).toBe('true');
  });

  it('a low-confidence keyword score does not say AI was paused', async () => {
    const actual = await api.evidence('cv-03', 'job-1');
    const stub = vi.spyOn(api, 'evidence').mockResolvedValue({
      ...actual,
      score: { ...actual.score, screened_by: 'rules_only' },
      extraction: { ...actual.extraction, screened_by: 'rules_only', fallback_reason: 'low_confidence' },
    });
    try {
      mount('/jobs/job-1');
      fireEvent.click(await screen.findByText('Le Hoang Nam'));
      const pane = within(await screen.findByTestId('evidence'));
      expect(await pane.findByText('Keyword Match')).toBeTruthy();
      expect(pane.queryByText(/AI paused/)).toBeNull();
    } finally { stub.mockRestore(); }
  });

  it('pane: band C needs 20+ characters before the shortlist button works', async () => {
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Vo Thanh Tam', {}, { timeout: 3000 }));
    const pane = await screen.findByTestId('evidence');
    const add = (await within(pane).findByText('Add to shortlist')).closest('button') as HTMLButtonElement;
    fireEvent.click(add);
    expect(add.disabled).toBe(true);
    expect((screen.getByLabelText('Shortlist Vo Thanh Tam') as HTMLInputElement).checked).toBe(false);
    fireEvent.change(within(pane).getByLabelText(/Why \(20\+ characters\)/), { target: { value: 'Strong referral from the branch head' } });
    expect(add.disabled).toBe(false);
    fireEvent.click(add);
    await within(pane).findByText('On shortlist');
  });

  it('search keeps every checked person in the dialog, even when none match', async () => {
    mount('/jobs/job-1');
    await screen.findByText('Le Hoang Nam');
    for (const cb of screen.getAllByRole('checkbox') as HTMLInputElement[]) if (cb.checked) fireEvent.click(cb);
    for (const name of ['Nguyen Thi Lan', 'Tran Minh Quan']) fireEvent.click(screen.getByLabelText('Shortlist ' + name));
    const search = screen.getByLabelText('Name');
    fireEvent.change(search, { target: { value: 'Lan' } });
    expect(screen.queryByText('Tran Minh Quan')).toBeNull();
    fireEvent.change(search, { target: { value: 'Hoang Nam' } });
    expect(screen.queryByText('Nguyen Thi Lan')).toBeNull();
    fireEvent.click(screen.getByText('Send to Risk (2)'));
    const dialog = await screen.findByRole('dialog', { name: 'Send to Risk · 2' });
    expect(await within(dialog).findByText('Nguyen Thi Lan')).toBeTruthy();
    expect(within(dialog).getByText('Tran Minh Quan')).toBeTruthy();
    expect(within(dialog).queryByText('Le Hoang Nam')).toBeNull();
  });

  it('a draft downgraded while open prompts for a private reason and retries', async () => {
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Send to Risk (2)'));
    const dialog = await screen.findByRole('dialog', { name: 'Send to Risk · 2' });
    const send = within(dialog).getByText('Create links').closest('button') as HTMLButtonElement;
    await waitFor(() => expect(send.disabled).toBe(false));
    await api.override('cv-01', 'job-1', 'C', 'Missing required certificate');
    fireEvent.click(send);
    const field = await within(dialog).findByLabelText(/Nguyen Thi Lan · Why/);
    expect(send.disabled).toBe(true);
    const note = 'Training course equivalent confirmed by panel';
    fireEvent.change(field, { target: { value: note } });
    fireEvent.click(send);
    await screen.findByRole('dialog', { name: 'Links ready · 2' });
    const draft = (await flow.shortlists(true)).find((x) => x.job_id === 'job-1')!;
    const saved = await flow.shortlist(draft.id);
    expect(saved.items.find((i) => i.cv_id === 'cv-01')?.rationale).toBe(note);
  });

  it('row: a C exception follows only its own shortlist item', async () => {
    mount('/jobs/job-1');
    const tick = await screen.findByLabelText('Shortlist Vo Thanh Tam') as HTMLInputElement;
    fireEvent.click(tick);
    expect(tick.checked).toBe(false);
    const pane = await screen.findByTestId('evidence');
    const reason = 'The work sample verified the missing skills';
    fireEvent.change(await within(pane).findByLabelText(/Why \(20\+ characters\)/), { target: { value: reason } });
    fireEvent.click(within(pane).getByText('Add to shortlist'));
    fireEvent.click(within(pane).getByLabelText('Close'));
    fireEvent.click(screen.getByText('Send to Risk (3)'));
    await waitFor(async () => {
      const made = (await flow.shortlists(true)).find((x) => x.job_id === 'job-1');
      expect(made).toBeTruthy();
      const sl = await flow.shortlist(made!.id);
      expect(sl.items.filter((i) => i.rationale)).toEqual([expect.objectContaining({ cv_id: 'cv-06', rationale: reason })]);
    });
    expect(JSON.stringify(localStorage)).not.toContain(reason);
  });

  it('blind drawer: a D exception must still provide a reason', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    await api.reset(); await api.setRole('recruiter');
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Engineer #06'));
    const pane = await screen.findByTestId('evidence');
    fireEvent.click(await within(pane).findByLabelText('More'));
    fireEvent.click(await screen.findByText('Blind CV'));
    fireEvent.click(await screen.findByText('Add to Client Guest Shortlist'));
    expect(await within(pane).findByLabelText(/Why \(20\+ characters\)/)).toBeTruthy();
    expect((screen.getByLabelText('Shortlist Engineer #06') as HTMLInputElement).checked).toBe(false);
  });

  it('standalone tenant: pills in the card header, More opens the blind CV drawer with its one primary', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    await api.reset(); await api.setRole('recruiter');
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Engineer #04', {}, { timeout: 3000 }));
    const pane = await screen.findByTestId('evidence');
    await within(pane).findByText('Codility: PASS');
    expect(within(pane).queryByText(/^English:/)).toBeNull();
    expect(within(pane).getAllByTitle('Page 1 · line 2').length).toBeGreaterThan(0);
    expect(within(pane).getByText(/^Agency: TalentBridge · Owned until 13 Jun 2027$/)).toBeTruthy();
    fireEvent.click(within(pane).getByLabelText('More'));
    fireEvent.click(await screen.findByText('Blind CV'));
    const drawer = await screen.findByTestId('drawer');
    expect(within(drawer).queryByText(/Residual PII Scan/)).toBeNull();
    expect(drawer.querySelectorAll('[data-primary]').length).toBe(1);
    fireEvent.click(within(drawer).getByText('Add to Client Guest Shortlist'));
    await within(pane).findByText('On shortlist');
  });

  it('send: requires separate reviewer addresses and creates one demo link per reviewer', async () => {
    mount('/jobs/job-1');
    await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 });
    fireEvent.click(screen.getByText('Send to Risk (2)'));
    const dlg = await screen.findByRole('dialog', { name: 'Send to Risk · 2' });
    expect(within(dlg).getByText('branch.manager@carbonbank.example')).toBeTruthy();
    fireEvent.click(within(dlg).getByText('Edit'));
    const mail = within(dlg).getByLabelText('Email, Risk Committee') as HTMLInputElement;
    expect(mail.value).toBe('risk.committee@carbonbank.example');
    const send = within(dlg).getByText('Create links').closest('button') as HTMLButtonElement;
    await waitFor(() => expect(send.disabled).toBe(false), { timeout: 4000 });
    expect(within(dlg).getByText('1 open position')).toBeTruthy();
    fireEvent.change(mail, { target: { value: '' } });
    expect(send.disabled).toBe(true);
    fireEvent.change(mail, { target: { value: 'BRANCH.MANAGER@carbonbank.example' } });
    expect(send.disabled).toBe(true);
    expect(within(dlg).getByRole('alert').textContent).toBe('Use different reviewer addresses');
    fireEvent.change(mail, { target: { value: 'risk@carbonbank.example' } });
    fireEvent.click(send);
    const done = await screen.findByRole('dialog', { name: 'Links ready · 2' }, { timeout: 3000 });
    expect(within(done).getAllByTestId('sent-line').map((l) => l.textContent)).toEqual([expect.stringContaining('Branch Manager'), expect.stringContaining('Risk Committee')]);
    expect(within(done).getAllByTestId('sent-line')[1].textContent).toContain('risk@carbonbank.example');
    expect(within(done).getAllByTestId('sent-line')[1].getAttribute('title')).toBe('Demo mailbox: no real email');
    expect(within(done).getAllByText('Copy link').length).toBe(2);
    expect(within(done).getAllByText('Open as guest').every((a) => a.closest('a')?.getAttribute('target') === '_blank')).toBe(true);
    expect(JSON.parse(localStorage.getItem('ats_guide_v2_default') ?? '{}').done).toContain('send');
    vi.stubGlobal('navigator', Object.create(navigator, { clipboard: { value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) } } }));
    try {
      fireEvent.click(within(done).getAllByText('Copy link')[0]);
      await screen.findByText('Copy failed');
      expect(screen.queryByText('Link copied')).toBeNull();
    } finally { vi.unstubAllGlobals(); }
  }, 15000);

  it('shortlists: a chased reviewer and a decision hash show only when the payload carries them', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    await api.reset(); await api.setRole('recruiter');
    mount('/shortlist?job=job-seed');
    expect((await screen.findByTestId('reminded', {}, { timeout: 3000 })).textContent).toMatch(/^Reminded /); // a person's reminder, not the DS "Auto-Reminder Sent"
    expect(screen.queryByText('Auto-Reminder Sent')).toBeNull();
    expect(screen.getByTitle('decision_hash').textContent).toBe('mock-7c1e04a9');
    cleanup();
    localStorage.setItem('mock_tenant', 'default');
    await api.reset();
    mount('/shortlist?job=job-seed');
    await screen.findAllByTestId('person', {}, { timeout: 3000 });
    expect(screen.queryByTestId('sla')).toBeNull();
    expect(screen.queryByTitle('decision_hash')).toBeNull();
  }, 15000);

  it('shortlists: row chips, graph and decision lines come from one function and cannot disagree', async () => {
    const d = await flow.shortlist('sl-seed');
    const [bm, rc] = d.links;
    // Risk Committee declines the first person and approves the second; Branch Manager approves both
    const items = d.items.map((it, i) => ({ ...it, decisions: [
      { audience: 'Branch Manager', link_id: bm.id, link_status: 'active', action: 'Approve Candidate', reason: '', at: '2026-12-15T02:00:00Z' },
      { audience: 'Risk Committee', link_id: rc.id, link_status: 'active', action: i === 0 ? 'Decline' : 'Approve Candidate', reason: i === 0 ? 'Exposure limit breached' : '', at: '2026-12-15T03:00:00Z' }] }));
    const t = decisionTrail({ items, links: d.links } as Pick<FlowShortlist, 'items' | 'links'>);
    expect(t.tags.map((x) => `${x.n} ${x.word}`)).toEqual(['1 Approved', '1 Declined']);
    expect(t.nodes.map((n) => [n.label, n.state])).toEqual([['Branch Manager', 'Approved'], ['Risk Committee', 'Declined']]);
    expect(t.people[0].lines.map((l) => l.word)).toEqual(['Approved', 'Declined']);
    expect(t.people[0].worst?.word).toBe('Declined');
    // one hold and nothing declined: the node reads Hold, and so does that person's chip
    const held = decisionTrail({ items: items.map((it, i) => ({ ...it, decisions: it.decisions.map((x, k) => (i === 0 && k === 1 ? { ...x, action: 'Request Changes / Hold' } : x)) })), links: d.links } as Pick<FlowShortlist, 'items' | 'links'>);
    expect([held.nodes[1].state, held.tags.map((x) => x.word)]).toEqual(['Hold', ['Approved', 'Hold']]);
    // a reviewer who has answered nobody is Pending and still owes
    const none = decisionTrail({ items: items.map((it) => ({ ...it, decisions: it.decisions.map((x, k) => (k === 1 ? { ...x, action: null, at: null } : x)) })), links: d.links } as Pick<FlowShortlist, 'items' | 'links'>);
    expect([none.nodes[1].state, none.nodes[1].owes, none.nodes[0].owes]).toEqual(['Pending', true, false]);
    // two reviewers, one answered: nobody is decided, so no chip says Approved
    expect(none.tags).toEqual([]);
    expect(none.people.map((p) => p.worst)).toEqual([null, null]);
  });

  it('shortlists: Remind chases a waiting reviewer once an hour; the trail leaves as CSV without an address', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-02']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    const rc = sent.links[1];
    await api.guestAnswer(String(sent.links[0].token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    mount('/shortlist?job=job-1');
    const lines = await screen.findAllByTestId('link-line', {}, { timeout: 3000 });
    expect(lines.length).toBe(2);
    fireEvent.click(within(lines[1]).getByText('Remind'));
    await waitFor(() => expect(within(screen.getAllByTestId('link-line')[1]).getByTestId('reminded').textContent).toMatch(/^Reminded /), { timeout: 4000 });
    expect(screen.queryByText('Auto-Reminder Sent')).toBeNull(); // a person clicked Remind: the node reads "Reminded {time}"
    expect(document.querySelectorAll('.approval-text')[1].textContent).toMatch(/^Risk CommitteeReminded \d/);
    expect(within(screen.getAllByTestId('link-line')[1]).queryByText('Remind')).toBeNull(); // one reminder an hour
    expect(within(screen.getAllByTestId('link-line')[0]).getByText('Remind')).toBeTruthy();
    expect((await flow.shortlist(sl.id)).links.map((l) => l.sla?.state)).toEqual([null, 'Auto-Reminder Sent']);
    await expect(flow.remind(sl.id, rc.id)).rejects.toMatchObject({ status: 409 });
    const csv = await flow.exportCsv(sl.id);
    const rows = csv.trim().split('\n');
    expect(rows[0]).toBe('job,unit,person,name,reviewer,decision,reason,answered_at,stage,stage_reason,interview_at,start_date');
    expect(rows.length).toBe(5);
    expect(rows[1]).toMatch(/^Credit Director,Hanoi Central Branch,Candidate #01,Nguyen Thi Lan,Branch Manager,Approve Candidate,,.+,Submitted,,,$/);
    expect(rows[2]).toContain(',Risk Committee,Pending,');
    expect(csv).not.toContain('@');
    expect(csv).not.toContain(String(rc.token));
    // Reject… asks for one line and will not go without it; the stage, the reason and the CSV then agree
    const first = screen.getAllByTestId('person')[0];
    fireEvent.click(within(first).getByText('Reject…'));
    const form = within(first).getByTestId('reject');
    expect((within(form).getByText('Reject').closest('button') as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(within(form).getByLabelText('Reason, one line'), { target: { value: 'Failed the committee interview' } });
    fireEvent.click(within(form).getByText('Reject'));
    await waitFor(() => expect(within(screen.getAllByTestId('person')[0]).getByTestId('exit-line').textContent).toBe('RejectedFailed the committee interview'), { timeout: 4000 });
    expect(within(screen.getAllByTestId('person')[0]).getByTestId('stage').textContent).toBe('StageRejected');
    expect(within(screen.getAllByTestId('person')[0]).queryByText('Reject…')).toBeNull();
    expect((await flow.exportCsv(sl.id)).split('\n')[1]).toMatch(/,Rejected,Failed the committee interview,,$/);
    await api.setRole('viewer');
    expect((await flow.exportCsv(sl.id)).split('\n')[1]).toMatch(/^Credit Director,Hanoi Central Branch,Candidate #01,,Branch Manager,/);
    await expect(flow.remind(sl.id, sent.links[1].id)).rejects.toMatchObject({ status: 403 });
    await api.setRole('recruiter');
    expect(screen.getByText('Export')).toBeTruthy();
  }, 20000);

  it('shortlists: answers on the row, decision log per reviewer, one next step', async () => {
    mount('/shortlist?job=job-seed');
    const row = await screen.findByTestId('row', {}, { timeout: 3000 });
    expect(row.textContent).toContain('Branch Credit Analyst');
    expect(row.textContent).toContain('2 of 2 decided');
    expect(within(row).getAllByTestId('tag').map((t) => t.textContent)).toEqual(['1 Approved', '1 Hold']);
    const people = await screen.findAllByTestId('person');
    expect(people[0].textContent).toContain('Candidate #01 · Le Hoang Nam');
    expect(within(people[0]).getAllByTestId('decision').map((d) => d.textContent)).toEqual([expect.stringMatching(/^Branch ManagerApproved/), expect.stringMatching(/^Risk CommitteeApproved/)]);
    expect(within(people[0]).queryByText('Decided')).toBeNull(); // the two answered lines already say it
    expect(screen.queryAllByTestId('expiry').length).toBe(0); // contract R1: each link carries its own expiry, in its security line
    expect(screen.getAllByTestId('link-sec').length).toBe(screen.getAllByTestId('link-line').length);
    expect(within(people[1]).queryByTestId('step')).toBeNull(); // Risk answered Hold: no step, an `Ask again` on that line
    expect(people[1].textContent).toContain('Ask for the 2024 loan book');
    expect(within(within(people[1]).getAllByTestId('decision')[1]).getByText('Ask again')).toBeTruthy();
    expect(within(people[0]).getByTestId('stage').textContent).toBe('StageSubmitted');
    expect(within(people[0]).getByTestId('stage').getAttribute('title')).toBe('Sent to the reviewers · Placed → VN-PaySync Pre-Payroll Handoff');
    expect((within(people[0]).getByLabelText('Interview time') as HTMLInputElement).value).toMatch(/T09:00$/); // prefilled: one click
    fireEvent.click(within(people[0]).getByText('Set interview'));
    await waitFor(() => expect(within(screen.getAllByTestId('person')[0]).getByText('Offer accepted')).toBeTruthy(), { timeout: 3000 });
    expect(within(screen.getAllByTestId('person')[0]).getByTestId('stage').textContent).toBe('StageFinalist');
    expect(within(screen.getAllByTestId('person')[0]).getByTestId('step-facts').textContent).toMatch(/^Interview \d\d \w{3} \d{4}, 09:00/);
  }, 15000);

  it('shortlists: the next step shows the status reply at once, even while a poll still carries the old stage', async () => {
    mount('/shortlist?job=job-seed');
    const people = await screen.findAllByTestId('person', {}, { timeout: 3000 });
    const stale = await flow.shortlist(String((await flow.shortlists(true)).find((x) => x.job_id === 'job-seed' && x.sent_at)?.id));
    const real = flow.shortlist;
    flow.shortlist = async () => structuredClone(stale);  // every poll after the click returns the pre-move payload
    try {
      fireEvent.click(within(people[0]).getByText('Set interview'));
      await waitFor(() => expect(within(screen.getAllByTestId('person')[0]).getByTestId('stage').textContent).toBe('StageFinalist'), { timeout: 1000 });
      expect(within(screen.getAllByTestId('person')[0]).getByText('Offer accepted')).toBeTruthy();
    } finally { flow.shortlist = real; }
  }, 15000);
});

// Second-check flows on the pane and the send modal (moved here from secondcheck.test.tsx with the v2 screens).
describe('second check on the evidence group screens (mock)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); mockSetMustCount(0); await api.setRole('fde'); await api.reset(); });
  afterEach(cleanup);
  async function pick(names: string[]) {
    await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 });
    for (const cb of screen.getAllByRole('checkbox') as HTMLInputElement[]) if (cb.checked) fireEvent.click(cb);
    for (const n of names) {
      const cb = screen.getByLabelText(`Shortlist ${n}`) as HTMLInputElement;
      fireEvent.click(cb);
      if (!cb.checked) {
        const pane = await screen.findByTestId('evidence');
        const why = await within(pane).findByLabelText(/Why \(20\+ characters\)/);
        fireEvent.change(why, { target: { value: 'Verified missing skills in a work sample' } });
        fireEvent.click(within(pane).getByText('Add to shortlist'));
        expect(cb.checked).toBe(true);
        fireEvent.click(within(pane).getByLabelText('Close'));
      }
    }
  }

  it('evidence pane: run for this CV goes pending then done', async () => {
    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Le Hoang Nam', {}, { timeout: 3000 }));
    const pane = await screen.findByTestId('evidence');
    const estimate = vi.spyOn(api, 'secondPass');
    fireEvent.click(await within(pane).findByRole('button', { name: 'Second AI check' }));
    const dlg = await screen.findByRole('dialog', { name: 'Second AI check · 1 CV' });
    expect(within(dlg).getByText('Le Hoang Nam')).toBeTruthy();
    expect(estimate.mock.calls).toEqual([['job-1', ['cv-03'], true]]);
    fireEvent.click(within(dlg).getByRole('button', { name: 'Run' }));
    await within(pane).findByTestId('second-pending', {}, { timeout: 3000 });
    expect(within(pane).queryByRole('button', { name: 'Second AI check' })).toBeNull();
    fireEvent.click(await within(pane).findByRole('button', { name: 'Compare scores' }, { timeout: 5000 }));
    expect(within(pane).getAllByTestId('second-reason').length).toBeGreaterThan(0);
    expect(estimate.mock.calls).toEqual([['job-1', ['cv-03'], true], ['job-1', ['cv-03']]]);
    estimate.mockRestore();
  }, 15000);

  const sendBtn = () => screen.getByText('Create links').closest('button') as HTMLButtonElement;

  it('modal: a flagged CV blocks the send and names who to review', async () => {
    mount('/jobs/job-1');
    await pick(['Nguyen Thi Lan', 'Do Quoc Bao']);
    fireEvent.click(screen.getByText('Send to Risk (2)'));
    const dlg = await screen.findByRole('dialog', { name: 'Review 1 flagged first' }, { timeout: 4000 });
    const candidate = within(dlg).getByRole('link', { name: 'Do Quoc Bao' });
    expect(candidate.getAttribute('href')).toMatch(/\?cv=.+/);
    expect(within(dlg).queryByText('Create links')).toBeNull();
    fireEvent.click(candidate);
    await within(await screen.findByTestId('evidence')).findByRole('heading', { name: 'Do Quoc Bao' });
  }, 20000);

  it('modal: removing the flagged name unblocks Send', async () => {
    mount('/jobs/job-1');
    await pick(['Nguyen Thi Lan', 'Do Quoc Bao']);
    fireEvent.click(screen.getByText('Send to Risk (2)'));
    const dlg = await screen.findByRole('dialog', { name: 'Review 1 flagged first' }, { timeout: 4000 });
    let rejectRemove: (e: Error) => void = () => undefined;
    const failed = vi.spyOn(api, 'removeFromShortlist').mockImplementationOnce(() => new Promise((_, reject) => { rejectRemove = reject; }));
    fireEvent.click(within(dlg).getByText('Remove from shortlist'));
    expect((within(dlg).getByText('Cancel') as HTMLButtonElement).disabled).toBe(true);
    rejectRemove(new Error('temporary failure'));
    await screen.findByText('Removal failed');
    expect(within(dlg).getByText('Do Quoc Bao')).toBeTruthy();
    expect(within(dlg).queryByText('Create links')).toBeNull();
    failed.mockRestore();
    fireEvent.click(within(dlg).getByText('Remove from shortlist'));
    await screen.findByRole('dialog', { name: 'Send to Risk · 1' }, { timeout: 4000 });
    await waitFor(() => expect(sendBtn().disabled).toBe(false), { timeout: 4000 });
  }, 20000);

  it('modal: pending disables Send, then passes', async () => {
    mount('/jobs/job-1');
    await pick(['Le Hoang Nam']);
    const initial = flow.shortlist;
    const checks = vi.spyOn(flow, 'shortlist').mockImplementationOnce(initial).mockRejectedValueOnce(new Error('temporary read failure'));
    fireEvent.click(screen.getByText('Send to Risk (1)'));
    await screen.findByTestId('check-pending', {}, { timeout: 4000 });
    expect(sendBtn().disabled).toBe(true);
    await waitFor(() => expect(sendBtn().disabled).toBe(false), { timeout: 5000 });
    expect(screen.queryByTestId('check-pending')).toBeNull();
    expect(checks.mock.calls.length).toBeGreaterThan(2);
    checks.mockRestore();
  }, 20000);

  it('modal: unavailable shows how many were not checked, then sends to every reviewer', async () => {
    mount('/jobs/job-1');
    await pick(['Nguyen Thi Lan', 'Dang Kim Ngan']);
    fireEvent.click(screen.getByText('Send to Risk (2)'));
    await screen.findByText('1 not second-checked', {}, { timeout: 4000 });
    await waitFor(() => expect(sendBtn().disabled).toBe(false), { timeout: 4000 });
    fireEvent.click(sendBtn());
    const dialog = await screen.findByRole('dialog', { name: 'Second check unavailable' });
    expect(within(dialog).getByText('Dang Kim Ngan')).toBeTruthy();
    expect(screen.queryAllByTestId('sent-line')).toHaveLength(0);
    fireEvent.click(within(dialog).getByText('Back'));
    expect(screen.queryAllByTestId('sent-line')).toHaveLength(0);
    fireEvent.click(sendBtn());
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'Second check unavailable' })).getByText('Send anyway'));
    await screen.findByRole('dialog', { name: 'Links ready · 2' }, { timeout: 3000 });
    expect(screen.getAllByTestId('sent-line').length).toBe(2);
  }, 20000);
});
