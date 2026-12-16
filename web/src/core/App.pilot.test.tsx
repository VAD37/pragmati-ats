import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { api, ApiError } from './api';
import { INSPECTOR as I } from './strings/inspector';

const mount = (path = '/') => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const pilot = async (tenant = 'default') => {
  localStorage.setItem('mock_tenant', tenant);
  const cfg = await api.tenant();
  vi.spyOn(api, 'tenant').mockResolvedValue({ ...cfg, pilot: true });
};

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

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
});
