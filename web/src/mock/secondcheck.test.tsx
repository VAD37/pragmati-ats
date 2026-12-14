import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api, linkBlock } from '../core/api';
import { CheckBanner, SecondCheckSection, SecondPassChip } from '../core/screens/SecondCheck';
import { AppProvider } from '../core/state';
import type { Row, SecondPass, Session, ShortlistCheck, TenantConfig } from '../core/types';

const done: SecondPass = {
  status: 'done', model: 'claude-sonnet-5-5', label: 'Second check', score: 78, band: 'B', delta: -18, disagrees: true,
  reasons: [{ text: 'Basel reporting has figures.', line_ids: ['p1.L4'] }], integrity: { status: 'clear', findings: [] },
};
const noop = () => undefined;
let cfg: TenantConfig; let ses: Session;

describe('second check components', () => {
  afterEach(cleanup);
  it('chip shows model, score and band; disagrees marker only when it disagrees', () => {
    const { rerender } = render(<SecondPassChip sp={done} />);
    expect(screen.getByTestId('second-chip').textContent).toBe('Sonnet 78 · B');
    expect(screen.getByTestId('second-disagrees').textContent).toBe('Disagrees');
    rerender(<SecondPassChip sp={{ ...done, disagrees: false }} />);
    expect(screen.queryByTestId('second-disagrees')).toBeNull();
    rerender(<SecondPassChip sp={{ status: 'none' }} />);
    expect(screen.queryByTestId('second-chip')).toBeNull();
    rerender(<SecondPassChip sp={{ status: 'pending' }} />);
    expect(screen.getByTestId('second-chip-pending')).toBeTruthy();
  });

  const section = (sp: SecondPass | undefined, jumps: string[] = []) => render(
    <SecondCheckSection sp={sp} canRun runBusy={false} onRun={noop} onJump={(id) => jumps.push(id)} review={null} busy={false} onReview={noop} />);

  it('evidence section: done shows score, band, delta, reasons with line chips and its own findings', () => {
    const jumps: string[] = [];
    section({ ...done, integrity: { status: 'flagged', findings: [{ kind: 'hidden_text', label: 'Text hidden from a person reading the page', line_refs: ['p1 L4'], action: 'Held back from the AI' }] } }, jumps);
    const sec = screen.getByTestId('second-section');
    expect(within(sec).getByText('78/100')).toBeTruthy();
    expect(within(sec).getByText('Band B')).toBeTruthy();
    expect(screen.getByTestId('second-delta').textContent).toBe('-18 against the first pass');
    expect(within(sec).getByText('Basel reporting has figures.')).toBeTruthy();
    fireEvent.click(within(sec).getAllByText('p.1 · L4')[0]);
    expect(jumps[0]).toBe('p1.L4');
    expect(screen.getByTestId('second-integrity')).toBeTruthy();
    expect(within(sec).getByText('Text hidden from a person reading the page')).toBeTruthy();
  });
  it('evidence section: none offers the run button; pending shows a spinner; unavailable shows its reason', () => {
    const { unmount } = section({ status: 'none' });
    expect(screen.getByText('Run second check')).toBeTruthy();
    unmount();
    const p = section({ status: 'pending' });
    expect(screen.getByTestId('second-pending').textContent).toContain('Second check running');
    expect(screen.queryByText('Run second check')).toBeNull();
    p.unmount();
    section({ status: 'unavailable', unavailable_reason: 'ai_off' });
    expect(screen.getByTestId('second-unavailable').textContent).toBe('The second check needs an AI call, and this demo server makes none.');
    expect(screen.queryByText('Run second check')).toBeNull();
  });
  it('evidence section: a budget stop shows its reason and allows a retry', () => {
    section({ status: 'unavailable', unavailable_reason: 'budget' });
    expect(screen.getByTestId('second-unavailable').textContent).toContain('budget cap');
    expect(screen.getByText('Run second check')).toBeTruthy();
  });

  const items = (st: SecondPass['status'][]): Row[] => st.map((s, i) => ({ cv_id: `c${i}`, display_name: `C${i}`, second_pass: { status: s } }) as unknown as Row);
  const banner = (check: ShortlistCheck, its: Row[] = []) => render(<AppProvider cfg={cfg} session={ses}><CheckBanner sid="sl-1" check={check} items={its} canWrite onChanged={noop} /></AppProvider>);
  it('banner: pending, passed, unavailable, failed', async () => {
    localStorage.setItem('mock_tenant', 'default');
    cfg = await api.tenant(); ses = await api.session();
    const a = banner({ status: 'pending', reasons: [] }, items(['pending', 'pending', 'done']));
    expect(screen.getByTestId('check-pending').textContent).toBe('Second check running on 2 CVs');
    a.unmount();
    const b = banner({ status: 'passed', reasons: [] });
    expect(screen.getByTestId('check-passed').textContent).toBe('Shortlist check passed');
    b.unmount();
    const c = banner({ status: 'unavailable', reasons: [] }, items(['unavailable', 'done', 'unavailable']));
    expect(screen.getByTestId('check-unavailable').textContent).toBe('2 CVs were not checked');
    c.unmount();
    banner({ status: 'failed', reasons: [{ cv_id: 'cv-05', display_name: 'Do Quoc Bao', kind: 'prompt_injection', label: 'Hidden instruction to the screening AI', source: 'second_pass' }] });
    const line = screen.getByTestId('check-line');
    expect(screen.getByText('Shortlist check failed')).toBeTruthy();
    expect(line.textContent).toContain('Do Quoc Bao');
    expect(line.textContent).toContain('Hidden instruction to the screening AI');
    expect(line.textContent).toContain('Found by the second check');
    for (const t of ['Confirm: exclude from shortlist', 'Clear: looks legitimate', 'Remove from shortlist']) expect(within(line).getByText(t)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/malicious|fraud|reject|hire/i);
  });
});

describe('second check (mock api)', () => {
  beforeEach(async () => { localStorage.setItem('mock_tenant', 'default'); await api.setRole('fde'); await api.reset(); });
  afterEach(cleanup);

  it('ranked rows carry second_pass; dry run estimates without starting; viewer-like role is refused', async () => {
    const r = await api.ranked('job-1');
    expect(r.rows.find((x) => x.cv_id === 'cv-01')?.second_pass).toMatchObject({ status: 'done', score: 78, disagrees: true });
    expect(r.rows.find((x) => x.cv_id === 'cv-03')?.second_pass?.status).toBe('none');
    const est = await api.secondPass('job-1', ['cv-01', 'cv-03', 'cv-04'], true);
    expect(est).toMatchObject({ n: 2, already_done: 1 });
    expect(est.estimate_usd).toBeGreaterThan(0);
    expect((await api.ranked('job-1')).rows.find((x) => x.cv_id === 'cv-03')?.second_pass?.status).toBe('none');
    await api.setRole('branch_manager');
    await expect(api.secondPass('job-1', ['cv-03'])).rejects.toMatchObject({ status: 403 });
  });

  it('the second check never changes the sort order', async () => {
    const before = (await api.ranked('job-1')).rows.map((x) => x.cv_id);
    await api.secondPass('job-1', ['cv-03', 'cv-04', 'cv-06']);
    await new Promise((r) => setTimeout(r, 700));
    const after = await api.ranked('job-1');
    expect(after.rows.map((x) => x.cv_id)).toEqual(before);
    expect(after.rows.find((x) => x.cv_id === 'cv-03')?.second_pass?.status).toBe('done');
  });

  it('the link answers 409 needs_review for a flagged CV; clear unblocks; confirmed + remove unblocks', async () => {
    const sl = await api.createShortlist('job-1', ['cv-01', 'cv-05']);
    const get = await api.shortlist(sl.id);
    expect(get.check?.status).toBe('failed');
    expect(get.check?.reasons[0]).toMatchObject({ cv_id: 'cv-05', source: 'second_pass' });
    const e = await api.createLink(sl.id, 72, false).catch((x) => x);
    expect(linkBlock(e)).toMatchObject({ needs_review: true, check: { status: 'failed' } });
    await api.reviewIntegrity('cv-05', 'confirmed', '');
    expect((await api.shortlist(sl.id)).check?.status).toBe('failed');
    await api.removeFromShortlist(sl.id, 'cv-05');
    expect((await api.shortlist(sl.id)).check?.status).toBe('passed');
    expect((await api.createLink(sl.id, 72, false)).status).toBe('active');
    const sl2 = await api.createShortlist('job-1', ['cv-05']);
    await api.reviewIntegrity('cv-05', 'cleared', '');
    expect((await api.shortlist(sl2.id)).check?.status).toBe('passed');
  });

  it('pending answers 409 pending; unavailable answers 409 needs_confirm_unchecked until confirm_unchecked', async () => {
    const p = await api.createShortlist('job-1', ['cv-03']);
    expect(p.second_pass?.pending).toBe(1);
    expect(linkBlock(await api.createLink(p.id, 72, false).catch((x) => x))).toMatchObject({ pending: true });
    const u = await api.createShortlist('job-1', ['cv-01', 'cv-09']);
    expect(linkBlock(await api.createLink(u.id, 72, false).catch((x) => x))).toMatchObject({ needs_confirm_unchecked: true, n: 1 });
    expect((await api.createLink(u.id, 72, false, false, true)).status).toBe('active');
  });

  function mount() { return render(<MemoryRouter initialEntries={['/jobs/job-1']}><App /></MemoryRouter>); }
  async function pick(names: string[]) {
    await screen.findByText('Nguyen Thi Lan', {}, { timeout: 3000 });
    for (const cb of screen.getAllByRole('checkbox') as HTMLInputElement[]) if (cb.checked) fireEvent.click(cb);
    for (const n of names) fireEvent.click(screen.getByLabelText(`Select ${n}`));
  }

  it('list: second check action shows N and cost, confirm shows the estimate, chips appear, order is kept', async () => {
    mount();
    await pick(['Le Hoang Nam', 'Pham Thu Ha']);
    const btn = await screen.findByText(/Second check \(2 CVs, about \$0\.02\)/, {}, { timeout: 3000 });
    const order = () => screen.getAllByRole('checkbox').map((c) => c.getAttribute('aria-label'));
    const before = order();
    expect(screen.getByText('Sonnet 78 · B')).toBeTruthy();
    expect(screen.getByText('Disagrees')).toBeTruthy();
    fireEvent.click(btn);
    const dlg = await screen.findByRole('dialog', { name: 'Run the second check?' });
    expect(dlg.textContent).toContain('about $0.02');
    fireEvent.click(within(dlg).getByText('Run second check'));
    await waitFor(() => expect(screen.getAllByText(/^Sonnet \d+ · [A-D]$/).length).toBeGreaterThanOrEqual(4), { timeout: 5000 });
    expect(order()).toEqual(before);
  }, 15000);

  it('evidence pane: run for this CV goes pending then done', async () => {
    mount();
    fireEvent.click(await screen.findByText('Le Hoang Nam', {}, { timeout: 3000 }));
    const pane = await screen.findByLabelText('CV evidence');
    fireEvent.click(await within(pane).findByText('Run second check'));
    const dlg = await screen.findByRole('dialog', { name: 'Run the second check?' });
    fireEvent.click(within(dlg).getByText('Run second check'));
    await within(pane).findByTestId('second-pending', {}, { timeout: 3000 });
    await waitFor(() => expect(within(pane).getByTestId('second-delta')).toBeTruthy(), { timeout: 5000 });
    expect(within(pane).getAllByTestId('second-reason').length).toBeGreaterThan(0);
  }, 15000);

  it('modal: a flagged CV fails the check, Send is off until it is cleared', async () => {
    mount();
    await pick(['Nguyen Thi Lan', 'Do Quoc Bao']);
    fireEvent.click(screen.getByText('Send to Risk Committee (2)'));
    const failed = await screen.findByTestId('check-failed', {}, { timeout: 4000 });
    expect(failed.textContent).toContain('Shortlist check failed');
    expect(failed.textContent).toContain('Do Quoc Bao');
    const send = screen.getByText('Create review link') as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    fireEvent.click(within(failed).getByText('Clear: looks legitimate'));
    await screen.findByTestId('check-passed', {}, { timeout: 4000 });
    await waitFor(() => expect((screen.getByText('Create review link') as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByText('Create review link'));
    await screen.findByText('Link ready', {}, { timeout: 3000 });
  }, 20000);

  it('modal: confirmed + remove from shortlist unblocks Send', async () => {
    mount();
    await pick(['Nguyen Thi Lan', 'Do Quoc Bao']);
    fireEvent.click(screen.getByText('Send to Risk Committee (2)'));
    const failed = await screen.findByTestId('check-failed', {}, { timeout: 4000 });
    fireEvent.click(within(failed).getByText('Confirm: exclude from shortlist'));
    await within(failed).findByText(/Remove it from the shortlist to send/);
    expect((screen.getByText('Create review link') as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(within(failed).getByText('Remove from shortlist'));
    await screen.findByTestId('check-passed', {}, { timeout: 4000 });
    await waitFor(() => expect((screen.getByText('Create review link') as HTMLButtonElement).disabled).toBe(false));
    expect(screen.getByRole('dialog').textContent).toContain('Send 1 candidates');
  }, 20000);

  it('modal: pending disables Send, then passes', async () => {
    mount();
    await pick(['Le Hoang Nam']);
    fireEvent.click(screen.getByText('Send to Risk Committee (1)'));
    const pend = await screen.findByTestId('check-pending', {}, { timeout: 4000 });
    expect(pend.textContent).toBe('Second check running on 1 CV');
    expect((screen.getByText('Create review link') as HTMLButtonElement).disabled).toBe(true);
    await screen.findByTestId('check-passed', {}, { timeout: 5000 });
    expect((screen.getByText('Create review link') as HTMLButtonElement).disabled).toBe(false);
  }, 20000);

  it('modal: unavailable asks how many were not checked, then sends with confirm_unchecked', async () => {
    mount();
    await pick(['Nguyen Thi Lan', 'Dang Kim Ngan']);
    fireEvent.click(screen.getByText('Send to Risk Committee (2)'));
    await screen.findByTestId('check-unavailable', {}, { timeout: 4000 });
    fireEvent.click(screen.getByText('Create review link'));
    const dlg = await screen.findByRole('dialog', { name: 'Send without a second check?' });
    expect(dlg.textContent).toContain('1 CV was not checked');
    fireEvent.click(within(dlg).getByText('Send anyway'));
    await screen.findByText('Link ready', {}, { timeout: 3000 });
  }, 20000);
});
