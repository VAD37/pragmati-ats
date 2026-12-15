import { describe, expect, it, afterEach, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../../App';
import { api } from '../../api';
import { eventFacts, eventMetric, matches } from './eventFacts';
import { quotaText, secs } from '../Inspector';
import { classMix } from '../CorePanel';
import { CORE_REPORT } from '../../../mock/coreReport';
import type { CoreReport } from '../../types.insp';
import type { InspectorEvent } from '../../types';

const ev = (name: string, props: Record<string, unknown> = {}): InspectorEvent => ({ id: 1, ts: '2026-12-15T07:02:00Z', name, props });

describe('inspector event lines', () => {
  it('reads the K11 events as short facts with a metric tag', () => {
    for (const [name, props] of [['job.created', { job_id: 'job-1' }], ['link.delivered', { audience: 'Risk Committee' }], ['decision.logged', { decision: 'Approved', reviewers: 2 }], ['submittal.moved', { status: 'Interview' }]] as const) {
      const f = eventFacts(ev(name, props));
      expect(f.length).toBeGreaterThan(0);
      expect(f.split(/\s+/).length).toBeLessThanOrEqual(5);
      expect(f).not.toMatch(/\.$/);
      expect(eventMetric(ev(name))).toBeTruthy();
    }
  });
  it('filters guards, cost and guest', () => {
    expect(matches(ev('guardrail.shown'), 'Guards')).toBe(true);
    expect(matches(ev('run.finished'), 'Cost')).toBe(true);
    expect(matches(ev('link.delivered'), 'Guest')).toBe(true);
    expect(matches(ev('guest.answered'), 'Guards')).toBe(false);
  });
  it('formats tiles and the quota pill', () => {
    expect(secs(412)).toBe('6.9 min');
    expect(secs(42)).toBe('42 s');
    expect(quotaText(4.2, 25)).toEqual({ text: 'AI Quota: $4.20 / $25 (17%)', warn: false });
    expect(quotaText(21, 25).text).toBe('AI Quota: 84% Used — Tier-1 Pre-Filter Active');
  });
});

describe('shared core numbers', () => {
  it('headline, bar and table come from one count and add up', () => {
    const mix = classMix(CORE_REPORT as unknown as CoreReport);
    expect(mix.n).toBe(94);
    expect(mix.core + mix.adapter + mix.config).toBe(mix.n);
    expect(((mix.core / mix.n) * 100).toFixed(1)).toBe('69.1');
  });
});

describe('inspector drawer (mock api)', () => {
  beforeEach(async () => { localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); });
  afterEach(cleanup);
  it('opens with status, tiles, one primary, and a kill switch confirm', async () => {
    render(<MemoryRouter initialEntries={['/']}><App /></MemoryRouter>);
    const btn = await screen.findByTitle('Inspector', {}, { timeout: 3000 });
    fireEvent.click(btn);
    const d = await screen.findByTestId('inspector');
    await waitFor(() => expect(within(d).getByText('$0.031')).toBeTruthy(), { timeout: 3000 });
    expect(within(d).getByText('Time to shortlist')).toBeTruthy();
    expect(d.querySelectorAll('[data-primary]').length).toBe(1);
    await waitFor(() => expect(within(d).getAllByText('job.created').length).toBeGreaterThan(0));
    fireEvent.click(within(d).getByText('Turn AI off'));
    const dlg = await screen.findByRole('dialog', { name: /Turn AI off for/ });
    expect(within(dlg).getByText('Other tenants: unchanged')).toBeTruthy();
    expect(within(dlg).getByLabelText('Reason (logged)')).toBeTruthy();
  });
});
