// Link security on Shortlists (contract R): the security line per reviewer link, Reissue, the link audit CSV. Mock api.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { flow } from '../core/api.flow';
import * as linksec from '../core/strings/linksec';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

describe('link security strings', () => {
  it('vi carries every en key; en stays within the word budget', () => {
    expect(Object.keys(linksec.vi).sort()).toEqual(Object.keys(linksec.en).sort());
    const texts = Object.values(linksec.en).filter((v): v is string => typeof v === 'string');
    for (const t of texts) { expect(t.split(/\s+/).length, t).toBeLessThanOrEqual(8); expect(t, t).not.toMatch(/[a-z]{3,}\.$/); }
    expect(linksec.en.reissue.split(' ').length).toBeLessThanOrEqual(3);
    expect(linksec.en.reissued.split(' ').length).toBeLessThanOrEqual(3);
  });
});

describe('link security (mock)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter'); });
  afterEach(() => cleanup());

  it('each reviewer link shows scope, expiry and opens; Reissue revokes the old key and adds a new line', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-02']);
    const sent = await flow.send(sl.id, { expiry_hours: 72, blind: false, recipients: cfg.guest.reviewers ?? [] });
    const [, rc] = sent.links;
    await api.guest(String(rc.token));
    await api.guestAnswer(String(rc.token), 'Nguyen Thi Lan', 'Approve Candidate', '');
    mount('/shortlist?job=job-1');
    const lines = await screen.findAllByTestId('link-line', {}, { timeout: 3000 });
    expect(lines.length).toBe(2);
    const secs = lines.map((l) => within(l).getByTestId('link-sec').textContent ?? '');
    expect(secs[0]).toMatch(/^Read-onlythis shortlistexpires \d\d \w{3} 2026, \d\d:\d\d ICTNot opened/);
    expect(secs[1]).toMatch(/Opened 1 · last \d\d \w{3}/);
    fireEvent.click(within(lines[1]).getByText('Reissue'));
    await waitFor(() => expect(screen.getAllByTestId('link-line').length).toBe(3), { timeout: 4000 });
    const after = screen.getAllByTestId('link-line');
    expect(after[1].textContent).toContain('Revoked');
    expect(within(after[1]).getByTestId('link-sec').textContent).toMatch(/^Opened 1 · last /); // dead: the use facts only, Revoked is said once
    expect(within(after[1]).queryByText('Reissue')).toBeNull(); // replaced: only the newest link of a reviewer can be reissued
    expect(within(after[2]).getByTestId('link-sec').textContent).toContain('Not opened');
    expect(screen.getByText('Old link revoked')).toBeTruthy();
    // the old key is dead, the new one opens and keeps the reviewer's answer
    await expect(api.guest(String(rc.token))).rejects.toMatchObject({ status: 410 });
    const links = (await flow.shortlist(sl.id)).links;
    expect(links.map((l) => l.status)).toEqual(['active', 'revoked', 'active']);
    expect(links[2].replaces).toBe(rc.id);
    expect(links[1].blocked).toBe(1);
    expect(links[1].scope?.actions).toEqual([]);
    expect(links[2].scope).toMatchObject({ view: 'named', actions: ['read', 'answer'], audience: 'Risk Committee' });
  }, 20000);

  it('link audit CSV: one row per link event, masked address, no token', async () => {
    const cfg = await api.tenant();
    const sl = await api.createShortlist('job-1', ['cv-01']);
    const sent = await flow.send(sl.id, { expiry_hours: 24, blind: false, recipients: cfg.guest.reviewers ?? [] });
    await api.guest(String(sent.links[0].token));
    await flow.revoke(sent.links[0].id);
    await expect(api.guest(String(sent.links[0].token))).rejects.toMatchObject({ status: 410 });
    const csv = await flow.linkAudit(sl.id);
    const rows = csv.trim().split('\n');
    expect(rows[0]).toBe('time,event,link_id,audience,address,actor,result,client,ip_tag,person');
    const events = rows.slice(1).map((r) => r.split(',')[1]);
    expect(events).toEqual(expect.arrayContaining(['sent', 'delivered', 'opened', 'revoked']));
    expect(rows.some((r) => /,opened,.*,guest,revoked,/.test(r))).toBe(true);
    expect(csv).not.toContain(String(sent.links[0].token));
    expect(csv).not.toContain('branch.manager@');
    expect(csv).toContain('b***@carbonbank.example');
  });
});
