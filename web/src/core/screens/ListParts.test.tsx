import { describe, expect, it, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, within } from '@testing-library/react';
import { api } from '../api';
import { AppProvider } from '../state';
import type { Row, SecondPass, ShortlistCheck } from '../types';
import { IntegrityReport } from './IntegrityReport';
import { KeywordConfirm } from './KeywordConfirm';
import { CheckBanner, SecondCheckSection, SecondPassChip } from './SecondCheck';

const finding = { kind: 'hidden_text', label: 'Text hidden from a person reading the page', line_refs: ['p1 L4'], action: 'Held back from the AI' };
const done: SecondPass = {
  status: 'done', model: 'claude-sonnet-5-5', label: 'Second check', score: 78, band: 'B', delta: -18, disagrees: true,
  reasons: [{ text: 'Basel reporting has figures.', line_ids: ['p1.L4'] }], integrity: { status: 'clear', findings: [] },
};
const noop = () => undefined;

describe('finding block', () => {
  afterEach(cleanup);
  it('title, Found:, one bullet with its line ref, then Exclude (with a reason) or Clear', () => {
    const jumps: string[] = []; const reviews: unknown[][] = [];
    render(<IntegrityReport integrity={{ status: 'flagged', findings: [finding] }} review={null} busy={false} onJump={(id) => jumps.push(id)} onReview={(d, n) => reviews.push([d, n])} />);
    const block = screen.getByTestId('integrity-report');
    expect(within(block).getByText('Possible manipulation found')).toBeTruthy();
    expect(within(block).getByText('Found:')).toBeTruthy();
    expect(within(block).getByText(finding.label)).toBeTruthy();
    expect(block.textContent).not.toContain('Held back from the AI');
    fireEvent.click(within(block).getByText('p.1 · L4'));
    expect(jumps).toEqual(['p1.L4']);
    fireEvent.click(within(block).getByText('Clear'));
    fireEvent.click(within(block).getByText('Exclude'));
    const save = within(block).getByText('Save').closest('button') as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.change(within(block).getByLabelText(/Why \(20\+ characters\)/), { target: { value: 'Hidden white text on page one' } });
    fireEvent.click(save);
    expect(reviews).toEqual([['cleared', ''], ['confirmed', 'Hidden white text on page one']]);
    expect(document.body.textContent).not.toMatch(/malicious|fraud|the system/i);
  });
  it('after a decision: one line with the role and the time; a clear CV shows nothing', () => {
    const { unmount } = render(<IntegrityReport integrity={{ status: 'flagged', findings: [finding] }} review={{ decision: 'cleared', by: 'recruiter', at: '2026-12-14T09:30:00Z', note: 'fine' }} busy={false} onJump={noop} onReview={noop} />);
    expect(screen.getByTestId('integrity-reviewed').textContent).toBe('Cleared · Recruiter · 14 Dec 2026, 16:30 ICT');
    expect(screen.queryByText('Exclude')).toBeNull();
    unmount();
    const { container } = render(<IntegrityReport integrity={{ status: 'clear', findings: [] }} review={null} busy={false} onJump={noop} onReview={noop} />);
    expect(container.textContent).toBe('');
  });
});

describe('second AI check', () => {
  afterEach(cleanup);
  const section = (sp: SecondPass | undefined, jumps: string[] = []) => render(
    <SecondCheckSection sp={sp} canRun runBusy={false} onRun={noop} onJump={(id) => jumps.push(id)} review={null} busy={false} onReview={noop} />);
  const openIt = () => fireEvent.click(within(screen.getByTestId('second-section')).getAllByRole('button')[0]);

  it('closed disclosure: the header carries the score, the band and Disagrees; the body has Why: bullets', () => {
    const jumps: string[] = [];
    section(done, jumps);
    const sec = screen.getByTestId('second-section');
    expect(sec.textContent).toBe('Second AI check · 78% · BDisagrees');
    openIt();
    expect(within(sec).getByText('Why:')).toBeTruthy();
    fireEvent.click(within(sec).getByText('p.1 · L4'));
    expect(jumps).toEqual(['p1.L4']);
  });
  it('opens by itself on an undecided finding and marks it as from the second check', () => {
    section({ ...done, integrity: { status: 'flagged', findings: [finding] } });
    expect(screen.getByTestId('second-integrity').textContent).toContain('· second check');
  });
  it('none: Run second check; pending: no button; AI off: Not run with its cause; budget: retry allowed', () => {
    const a = section({ status: 'none' }); openIt();
    expect(screen.getByText('Run second check')).toBeTruthy(); a.unmount();
    const p = section({ status: 'pending' }); openIt();
    expect(screen.getByTestId('second-pending').textContent).toBe('Running');
    expect(screen.queryByText('Run second check')).toBeNull(); p.unmount();
    const u = section({ status: 'unavailable', unavailable_reason: 'ai_off' }); openIt();
    expect(screen.getByTestId('second-unavailable').textContent).toBe('Not run · AI paused');
    expect(screen.queryByText('Run second check')).toBeNull(); u.unmount();
    section({ status: 'unavailable', unavailable_reason: 'budget' }); openIt();
    expect(screen.getByText('Run second check')).toBeTruthy();
  });
  it('chip for lines outside the list', () => {
    const { rerender } = render(<SecondPassChip sp={done} />);
    expect(screen.getByTestId('second-chip').textContent).toBe('Sonnet 78% · B');
    expect(screen.getByTestId('second-disagrees').textContent).toBe('Disagrees');
    rerender(<SecondPassChip sp={{ status: 'none' }} />);
    expect(screen.queryByTestId('second-chip')).toBeNull();
  });
  it('shortlist check: nothing when passed, one fact when unchecked, names to review when failed', async () => {
    localStorage.setItem('mock_tenant', 'default');
    const cfg = await api.tenant(); const ses = await api.session();
    const items = (st: SecondPass['status'][]): Row[] => st.map((s, i) => ({ cv_id: `c${i}`, display_name: `C${i}`, second_pass: { status: s } }) as unknown as Row);
    const banner = (check: ShortlistCheck, its: Row[] = []) => render(<AppProvider cfg={cfg} session={ses}><CheckBanner sid="sl-1" check={check} items={its} canWrite onChanged={noop} /></AppProvider>);
    const a = banner({ status: 'passed', reasons: [] });
    expect(a.container.textContent).toBe(''); a.unmount();
    const b = banner({ status: 'unavailable', reasons: [] }, items(['unavailable', 'done', 'unavailable']));
    expect(screen.getByTestId('check-unavailable').textContent).toBe('2 not second-checked'); b.unmount();
    banner({ status: 'failed', reasons: [{ cv_id: 'cv-05', display_name: 'Do Quoc Bao', kind: 'prompt_injection', label: 'Hidden instruction to the screening AI', source: 'second_pass' }] });
    expect(screen.getByText('Review 1 flagged first')).toBeTruthy();
    expect(screen.getByTestId('check-line').textContent).toContain('Do Quoc Bao');
    expect(document.body.textContent).not.toMatch(/malicious|fraud|reject|hire/i);
  });
});

describe('keyword confirm', () => {
  afterEach(cleanup);
  it('title and two facts; the primary waits', () => {
    let waited = 0; let sent = 0;
    render(<KeywordConfirm k={2} n={3} onWait={() => { waited++; }} onSend={() => { sent++; }} />);
    const dlg = screen.getByRole('dialog', { name: 'Keyword scores only' });
    expect(dlg.textContent).toContain('2 of 3 ranked by keyword rules');
    expect(dlg.textContent).toContain('Band match vs reference: 63% (AI 83%)');
    expect(within(dlg).getByText('Wait for AI').closest('button')?.hasAttribute('data-primary')).toBe(true);
    fireEvent.click(within(dlg).getByText('Send anyway'));
    fireEvent.click(within(dlg).getByText('Wait for AI'));
    expect([waited, sent]).toEqual([1, 1]);
  });
});
