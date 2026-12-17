import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { api, ApiError } from './api';
import { flow } from './api.flow';
import { jobsApi } from './api.jobs';
import { POD_KEY } from './state';
import { INSPECTOR as I } from './strings/inspector';

const mount = (path = '/') => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const pilot = async (tenant = 'default') => {
  localStorage.setItem('mock_tenant', tenant);
  const cfg = await api.tenant();
  vi.spyOn(api, 'tenant').mockResolvedValue({ ...cfg, pilot: true });
};

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('pilot boot and navigation', () => {
  it('fails closed if the upstream session request fails', async () => {
    await pilot();
    vi.spyOn(api, 'session').mockRejectedValue(new ApiError(401, 'Unauthorized'));
    const jobs = vi.spyOn(api, 'jobs');
    mount();
    expect((await screen.findByRole('alert')).textContent).toContain('Workspace did not load');
    expect(jobs).not.toHaveBeenCalled();
  });

  it('opens a review link for a reviewer without polling staff endpoints', async () => {
    await pilot();
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'guest', roles: ['guest'], pilot: true });
    const staffCalls = [vi.spyOn(api, 'health'), vi.spyOn(api, 'jobs'), vi.spyOn(api, 'metrics')];
    mount('/g/demo');
    await screen.findByTestId('guest-body');
    expect(screen.queryByTestId('shell-nav')).toBeNull();
    expect(staffCalls.every((call) => call.mock.calls.length === 0)).toBe(true);
  });

  it('shows a review-link state outside the token route for a reviewer', async () => {
    await pilot();
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'guest', roles: ['guest'], pilot: true });
    const jobs = vi.spyOn(api, 'jobs');
    mount('/jobs/new');
    await screen.findByText('Review link required');
    expect(jobs).not.toHaveBeenCalled();
  });

  it.each(['recruiter', 'fde', 'admin', 'branch_manager', 'risk_committee', 'exec_hr', 'viewer'])(
    'keeps Shared core out of Carbon navigation for %s', async (role) => {
      vi.spyOn(api, 'session').mockResolvedValue({ role, roles: [role] });
      const { container } = mount();
      const roleSwitch = await screen.findByTestId('role-switch');
      fireEvent.click(within(roleSwitch).getByRole('button'));
      expect(container.querySelector('a[href="/core"]')).toBeNull();
    },
  );

  it('keeps the Carbon judge deep link in the pilot', async () => {
    await pilot();
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'fde', roles: ['fde'], pilot: true });
    const { container } = mount('/core');
    await screen.findByRole('heading', { name: 'Shared core' });
    expect(container.querySelector('a[href="/core"]')).toBeNull();
  });

  it('keeps the Silico demo link in the FDE role menu', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'fde', roles: ['fde'] });
    const { container } = mount();
    fireEvent.click(within(await screen.findByTestId('role-switch')).getByRole('button'));
    expect(container.querySelector('a[role="menuitem"][href="/core"]')?.textContent).toBe('Shared core');
  });

  it('keeps the Silico pilot link in the FDE toolbar', async () => {
    await pilot('silico');
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'fde', roles: ['fde'], pilot: true });
    mount();
    expect((await screen.findByRole('link', { name: 'Shared core' })).getAttribute('href')).toBe('/core');
  });

  it('shows the assigned role and pod without demo controls', async () => {
    await pilot('silico');
    vi.spyOn(api, 'session').mockResolvedValue({
      role: 'pod_lead', roles: ['pod_lead'], pilot: true,
      pod: 'us-fintech-pod', pods: [{ id: 'us-fintech-pod', name: 'US FinTech Pod' }], pod_roles: ['pod_lead'],
    });
    mount('/jobs/new');
    const header = (await screen.findByText('Pod lead')).closest('header')!;
    expect(within(header).getByText('US FinTech Pod')).toBeTruthy();
    expect(screen.queryByTestId('pod-switch')).toBeNull();
    expect(screen.queryByTestId('role-switch')).toBeNull();
    expect(within(header).queryByRole('button', { name: /Guide/ })).toBeNull();
    expect(screen.queryByTestId('use-sample')).toBeNull();
  });

  it('creates a pasted demand in the assigned pod despite a stored demo selection', async () => {
    await pilot('silico');
    localStorage.setItem(POD_KEY, 'eu-retail-pod');
    const assigned = { id: 'us-fintech-pod', name: 'US FinTech Pod' };
    vi.spyOn(api, 'session').mockResolvedValue({
      role: 'recruiter', roles: ['recruiter'], pilot: true, pod: assigned.id, pods: [assigned], pod_roles: ['recruiter'],
    });
    const create = vi.spyOn(jobsApi, 'create').mockResolvedValue({ id: 'new-demand', title: 'New demand', unit: assigned.name });
    const sample = await jobsApi.sampleJd();
    mount('/jobs/new');
    fireEvent.change(await screen.findByRole('textbox', { name: 'Demand text' }), { target: { value: sample.text } });
    fireEvent.click(screen.getByRole('button', { name: 'Draft criteria' }));
    const unit = await screen.findByRole<HTMLInputElement>('textbox', { name: 'Client Pod' });
    expect(unit.readOnly).toBe(true);
    expect(unit.value).toBe(assigned.name);
    fireEvent.click(screen.getByRole('button', { name: 'Create only' }));
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ unit: assigned.name }), assigned.id);
  });

  it('leaves Inspector diagnostics reachable without reset or AI controls', async () => {
    await pilot();
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'fde', roles: ['fde'], pilot: true });
    sessionStorage.setItem('ats_inspector_tab', 'controls');
    mount();
    fireEvent.click(await screen.findByTestId('inspector-open'));
    const inspector = within(await screen.findByTestId('inspector'));
    expect(inspector.getByText('Events')).toBeTruthy();
    expect(inspector.queryByText('Controls')).toBeNull();
    expect(inspector.queryByText(/Turn AI (off|on)/)).toBeNull();
    fireEvent.click(inspector.getByText('Health'));
    fireEvent.click(inspector.getByText(I.runbook));
    expect(inspector.queryByRole('button', { name: I.probe })).toBeNull();
  });

  it('uses the assigned reviewers and lets staff copy links for manual delivery', async () => {
    localStorage.setItem('mock_tenant', 'default');
    await api.setRole('recruiter');
    await api.reset();
    const cfg = await api.tenant();
    const reviewers = [
      { audience: 'Branch Manager', email: 'branch@pilot.example' },
      { audience: 'Risk Committee', email: 'risk@pilot.example' },
    ];
    vi.spyOn(api, 'tenant').mockResolvedValue({ ...cfg, pilot: true, guest: { ...cfg.guest, reviewers } });
    vi.spyOn(api, 'session').mockResolvedValue({ role: 'recruiter', roles: ['recruiter'], pilot: true });
    const send = vi.spyOn(flow, 'send').mockRejectedValueOnce(new ApiError(403, '{"detail":"Choose an assigned pilot reviewer"}'));
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal('navigator', Object.create(navigator, { clipboard: { value: { writeText } } }));

    mount('/jobs/job-1');
    fireEvent.click(await screen.findByText('Send to Risk (2)'));
    const dialog = within(await screen.findByRole('dialog', { name: 'Send to Risk · 2' }));
    expect(dialog.getByText('Manual delivery · no email sent')).toBeTruthy();
    fireEvent.click(dialog.getByText('Edit'));
    expect(dialog.queryByLabelText('Email, Risk Committee')).toBeNull();
    expect(dialog.getByText(reviewers[1].email)).toBeTruthy();
    fireEvent.change(dialog.getByLabelText('Expires'), { target: { value: '24' } });
    const create = dialog.getByRole<HTMLButtonElement>('button', { name: 'Create links' });
    await waitFor(() => expect(create.disabled).toBe(false));
    fireEvent.click(create);
    await screen.findByText('Reviewer assignment changed');
    fireEvent.click(dialog.getByRole('button', { name: 'Create links' }));

    const ready = within(await screen.findByRole('dialog', { name: 'Links ready · 2' }));
    expect(send).toHaveBeenLastCalledWith(expect.any(String), expect.objectContaining({ recipients: reviewers, expiry_hours: 24 }));
    expect(ready.getByText('Manual delivery · no email sent')).toBeTruthy();
    expect(ready.queryByRole('link', { name: 'Open as guest' })).toBeNull();
    const first = within(ready.getAllByTestId('sent-line')[0]);
    fireEvent.click(first.getByRole('button', { name: 'Copy link' }));
    const link = writeText.mock.lastCall?.[0];
    expect(link).toContain('/g/');
    fireEvent.click(first.getByRole('button', { name: 'View email' }));
    const email = within(await screen.findByRole('dialog', { name: `Email · ${reviewers[0].audience}` }));
    expect(email.getByText('Manual delivery · no email sent')).toBeTruthy();
    fireEvent.click(await email.findByRole('button', { name: 'Copy body' }));
    expect(writeText.mock.lastCall?.[0]).toContain(link);
    expect(email.getByTitle(`Email to ${reviewers[0].audience}`).getAttribute('srcdoc')).not.toContain('/g/');
  });
});
