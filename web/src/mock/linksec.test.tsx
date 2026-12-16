// Link security on Shortlists (contract R): the security line per reviewer link, Reissue, the link audit CSV. Mock api.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { flow } from '../core/api.flow';
import { jobsApi } from '../core/api.jobs';
import { mailApi } from '../core/api.mail';
import { knownLink, rememberLink } from '../core/reviewLinks';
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
  const clipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter'); });
  afterEach(() => {
    cleanup();
    if (clipboard) Object.defineProperty(navigator, 'clipboard', clipboard);
    else Reflect.deleteProperty(navigator, 'clipboard');
  });

  it.each(['default', 'silico'] as const)('copies the scoped email and replaces the old link on %s', async (tenant) => {
    localStorage.setItem('mock_tenant', tenant);
    await api.setRole('fde'); await api.reset(); await api.setRole('recruiter');
    const writeText = vi.fn<(value: string) => Promise<void>>().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
    const silico = tenant === 'silico';
    const title = 'Observability Engineer';
    const job = silico ? (await jobsApi.create({ title, unit: 'US FinTech Pod', criteria: {
      title, role_family: 'backend', required_years: 9, skills: [], nice_to_haves: [],
      must_haves: [{ id: 'm1', text: 'Operate distributed tracing', keywords: ['tracing'] }],
    } })).id : 'job-1';
    const cfg = await api.tenant();
    const shortlist = await api.createShortlist(job, [silico ? 'cv-13' : 'cv-01'], silico ? { 'cv-13': 'Relevant production tracing experience' } : undefined);
    const reviewers = cfg.guest.reviewers ?? [];
    const preview = await mailApi.preview(shortlist.id, { audience: reviewers[0].audience, blind: silico, expiry_hours: 72 });
    expect(preview.text).toContain('/g/preview');
    if (silico) expect(preview.text).toContain('Must-haves: Operate distributed tracing');
    await waitFor(async () => expect((await flow.shortlist(shortlist.id)).check?.status).toBe('passed'), { timeout: 4500 });
    const { links } = await flow.send(shortlist.id, { expiry_hours: 72, blind: silico, recipients: reviewers });
    for (const link of links) {
      rememberLink(link, link.url!);
      expect(knownLink({ ...link, expires_at: '2099-12-31T00:00:00Z' })).toBeNull();
    }
    mount(`/shortlist?job=${job}`);
    const rows = await screen.findAllByTestId('link-line', {}, { timeout: 4000 });
    for (const [index, link] of links.entries()) {
      fireEvent.click(within(rows[index]).getByRole('button', { name: 'View email' }));
      const drawer = screen.getByRole('dialog', { name: `Email · ${link.audience}` });
      expect(within(drawer).getByText('Demo · no email sent')).toBeTruthy();
      expect(within(drawer).getByText(link.email!)).toBeTruthy();
      fireEvent.click(await within(drawer).findByRole('button', { name: 'Copy subject' }));
      const subject = writeText.mock.lastCall?.[0] ?? '';
      expect(subject).toBe((await mailApi.ofLink(shortlist.id, link.id)).subject);
      fireEvent.click(within(drawer).getByRole('button', { name: 'Copy body' }));
      const body = writeText.mock.lastCall?.[0] ?? '';
      expect(body).toContain(`Open shortlist: ${window.location.origin}${link.url}`);
      expect(body).toContain(`${link.url}?c=${silico ? 'Engineer' : 'Candidate'}%20%2301`);
      expect(body).toContain(silico ? 'Must-haves: Operate distributed tracing' : 'Must-haves: Credit analysis');
      for (const other of links.filter((l) => l.id !== link.id)) expect(body).not.toContain(other.url);
      fireEvent.click(within(drawer).getByRole('button', { name: 'Copy email' }));
      expect(writeText.mock.lastCall?.[0]).toBe(`Subject: ${subject}\n\n${body}`);
      fireEvent.click(within(drawer).getByRole('button', { name: 'Close' }));
    }

    const old = links[0];
    fireEvent.click(within(rows[0]).getByRole('button', { name: 'Reissue' }));
    await waitFor(() => expect(screen.getAllByTestId('link-line')).toHaveLength(links.length + 1));
    await expect(api.guest(old.token!)).rejects.toMatchObject({ status: 410 });
    fireEvent.click(within(rows[0]).getByRole('button', { name: 'View email' }));
    const historical = screen.getByRole('dialog', { name: `Email · ${old.audience}` });
    const frame = await within(historical).findByTitle(`Email to ${old.audience}`);
    expect(frame.getAttribute('srcdoc')).not.toContain('href=');
    expect(within(historical).queryByRole('button', { name: 'Copy body' })).toBeNull();
    fireEvent.click(within(historical).getByRole('button', { name: 'Close' }));

    const fresh = screen.getAllByTestId('link-line')[links.length];
    const href = within(fresh).getByRole('link', { name: 'Open as guest' }).getAttribute('href')!;
    fireEvent.click(within(fresh).getByRole('button', { name: 'View email' }));
    const drawer = screen.getByRole('dialog', { name: `Email · ${old.audience}` });
    fireEvent.click(await within(drawer).findByRole('button', { name: 'Copy body' }));
    expect(writeText.mock.lastCall?.[0]).toContain(href);
    expect(writeText.mock.lastCall?.[0]).not.toContain(old.url);
  }, 20000);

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
