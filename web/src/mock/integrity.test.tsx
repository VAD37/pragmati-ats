import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';
import { IntegrityReport } from '../core/screens/IntegrityReport';
import { IntegrityBadge } from '../core/components/ui';
import { refToLineId } from '../core/util';

const finding = { kind: 'hidden_text', label: 'Text hidden from a person reading the page', line_refs: ['p1 L4'], action: 'Held back from the AI' };

describe('integrity components', () => {
  afterEach(cleanup);
  it('badge shows only for flagged rows, in plain words', () => {
    const { rerender } = render(<IntegrityBadge row={{ integrity: { status: 'flagged' } }} />);
    expect(screen.getByText('Possible manipulation')).toBeTruthy();
    rerender(<IntegrityBadge row={{ integrity: { status: 'clear' } }} />);
    expect(screen.queryByText('Possible manipulation')).toBeNull();
  });
  it('report shows finding, line jump, action and the two decisions', () => {
    const jumps: string[] = []; const reviews: unknown[][] = [];
    render(<IntegrityReport integrity={{ status: 'flagged', findings: [finding] }} review={null} busy={false} onJump={(id) => jumps.push(id)} onReview={(d, n) => reviews.push([d, n])} />);
    expect(screen.getByText('Text hidden from a person reading the page')).toBeTruthy();
    expect(screen.getByText('Held back from the AI')).toBeTruthy();
    fireEvent.click(screen.getByText('p.1 · L4'));
    expect(jumps).toEqual(['p1.L4']);
    fireEvent.change(screen.getByLabelText('Note for the record'), { target: { value: 'checked the PDF' } });
    fireEvent.click(screen.getByText('Confirm: exclude from shortlist'));
    fireEvent.click(screen.getByText('Clear: looks legitimate'));
    expect(reviews).toEqual([['confirmed', 'checked the PDF'], ['cleared', 'checked the PDF']]);
    expect(document.body.textContent).not.toMatch(/malicious|fraud/i);
  });
  it('after review shows who, when and decision instead of buttons', () => {
    render(<IntegrityReport integrity={{ status: 'flagged', findings: [finding] }} review={{ decision: 'cleared', by: 'recruiter', at: '2026-12-14T09:30:00Z', note: 'fine' }} busy={false} onJump={() => undefined} onReview={() => undefined} />);
    expect(screen.getByText('Cleared: looks legitimate')).toBeTruthy();
    expect(screen.getByText(/by recruiter · 2026-12-14 09:30/)).toBeTruthy();
    expect(screen.queryByText('Confirm: exclude from shortlist')).toBeNull();
  });
  it('clear CV shows a quiet line only', () => {
    render(<IntegrityReport integrity={{ status: 'clear', findings: [] }} review={null} busy={false} onJump={() => undefined} onReview={() => undefined} />);
    expect(screen.getByText('No manipulation found')).toBeTruthy();
    expect(screen.queryByText('Confirm: exclude from shortlist')).toBeNull();
  });
  it('maps finding refs to line ids', () => {
    expect(refToLineId('p1 L12')).toBe('p1.L12');
    expect(refToLineId('p2.L3')).toBe('p2.L3');
  });
});

describe('automated intake (mock api + screens)', () => {
  beforeEach(async () => { localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); await api.reset(); });
  afterEach(cleanup);

  it('pull gives 10 new, 6 flagged; second pull gives none; viewer gets 403', async () => {
    const r = await api.pullIntake('job-1');
    expect(r.received).toBe(10);
    expect((await api.integrity('job-1')).flagged.length).toBe(6);
    expect((await api.pullIntake('job-1')).received).toBe(0);
    await api.setRole('branch_manager');
    await expect(api.pullIntake('job-1')).rejects.toMatchObject({ status: 403 });
  });

  it('button -> result line -> flagged filter -> report -> review', async () => {
    render(<MemoryRouter initialEntries={['/jobs/job-1']}><App /></MemoryRouter>);
    const btn = await screen.findByText('Pull new applications from VietJobs board', {}, { timeout: 3000 });
    fireEvent.click(btn);
    const res = await screen.findByTestId('pull-result', {}, { timeout: 8000 });
    await waitFor(() => expect(res.textContent).toContain('10 new applications · 6 flagged for review'), { timeout: 8000 });
    fireEvent.click(within(res).getByText('Show flagged'));
    await waitFor(() => expect(screen.getAllByText('Possible manipulation').length).toBe(6), { timeout: 3000 });
    expect(screen.queryByText('Hoang Gia Bao')).toBeNull();
    fireEvent.click(screen.getByText('Mai Xuan Truc'));
    const rep = await screen.findByTestId('integrity-report');
    expect(within(rep).getByText('Hidden instruction to the screening AI')).toBeTruthy();
    fireEvent.click(within(rep).getByText('Clear: looks legitimate'));
    await waitFor(() => expect(screen.getByTestId('integrity-reviewed').textContent).toContain('Cleared: looks legitimate'));
    expect((await api.integrity('job-1')).reviewed).toBe(1);
  }, 20000);

  it('benign lookalike is clear', async () => {
    await api.pullIntake('job-1');
    const ev = await api.evidence('feed-05', 'job-1');
    expect(ev.integrity?.status).toBe('clear');
  });

  it('hides the pull button when the tenant has intake disabled', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    render(<MemoryRouter initialEntries={['/jobs/job-1']}><App /></MemoryRouter>);
    await screen.findByText('Active Demands', {}, { timeout: 3000 });
    expect(screen.queryByText(/Pull new applications/)).toBeNull();
  });
});
