// Contract Q1: the pod control. A recruiter filters Home by pod; a pod lead sees only the pod led. Only where the tenant has pods.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { api } from '../api';

const mount = (path = '/') => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const jobRows = () => within(screen.getByTestId('list')).getAllByTestId('row');

describe('pod control (mock api)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'silico'); await api.reset(); await api.setRole('recruiter'); });
  afterEach(() => cleanup());

  it('recruiter: All pods, then one pod narrows Home to that pod\'s demands', async () => {
    mount();
    await screen.findAllByText('Go/Kubernetes Platform Engineer', {}, { timeout: 3000 });
    const all = jobRows().length;
    const pick = screen.getByTestId('pod-switch') as HTMLSelectElement;
    expect(pick.value).toBe('');
    fireEvent.change(pick, { target: { value: 'eu-retail-pod' } });
    await waitFor(() => expect(jobRows().length).toBeLessThan(all));
    for (const r of jobRows()) expect(r.textContent).toContain('EU Retail Pod');
  });

  it('pod lead: the role menu offers Pod lead; the server scope shows one pod, no All pods', async () => {
    mount();
    await screen.findAllByText('Go/Kubernetes Platform Engineer', {}, { timeout: 3000 });
    fireEvent.click(within(screen.getByTestId('role-switch')).getByRole('button'));
    fireEvent.click(screen.getByText('Pod lead'));
    await waitFor(() => expect((screen.getByTestId('pod-switch') as HTMLSelectElement).value).toBe('us-fintech-pod'));
    expect(within(screen.getByTestId('pod-switch')).queryByText('All pods')).toBeNull();
    await waitFor(() => { for (const r of jobRows()) expect(r.textContent).toContain('US FinTech Pod'); });
    expect(screen.queryAllByText('Go/Kubernetes Platform Engineer').length).toBe(0);
  });

  it('Carbon has no pod control', async () => {
    localStorage.setItem('mock_tenant', 'default'); await api.reset();
    mount();
    await screen.findAllByText('Credit Director', {}, { timeout: 3000 });
    expect(screen.queryByTestId('pod-switch')).toBeNull();
  });
});
