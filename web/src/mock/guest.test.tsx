import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../core/App';
import { api } from '../core/api';

const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const ready = () => waitFor(() => expect(document.querySelector('[data-testid="guest-body"]')).toBeTruthy(), { timeout: 3000 });
const text = () => document.body.textContent ?? '';
const primary = () => document.querySelectorAll('[data-primary]');

describe('guest page (mock api)', () => {
  beforeEach(async () => { localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); });
  afterEach(cleanup);

  it('Carbon: packet body, DS strip, evidence with trust chips, one primary, no name', async () => {
    mount('/g/demo');
    await ready();
    expect(text()).toContain('Read-Only Scoped Review · Expires in 71h');
    expect(screen.getByTestId('page-title').textContent).toContain('Risk Committee');
    expect(screen.getByText('Candidate 1 of 3')).toBeTruthy();
    expect(screen.getByText('96% · Strong Criteria Match')).toBeTruthy();
    expect(screen.getByText('PII Redacted Pre-Inference')).toBeTruthy();
    expect(screen.getByText('RLS Context Verified')).toBeTruthy();
    expect(screen.getByText(/Parsed: 4\/4 pages \(11,420 chars\)/)).toBeTruthy();
    expect(document.querySelector('.gp-packet .two-col')).toBeTruthy();
    expect(primary().length).toBe(1);
    expect(primary()[0].textContent).toBe('Approve Candidate');
    expect(text()).not.toContain('Nguyen Thi Lan');
    expect(document.querySelector('a[href]')).toBeNull(); // no link into the app
  });

  it('a citation chip highlights the CV line', async () => {
    mount('/g/demo');
    await ready();
    fireEvent.click(screen.getAllByTitle('Cited line')[1]);
    await waitFor(() => expect(document.querySelector('.gp-line.hit')?.getAttribute('data-line')).toBe('p1.L3'));
  });

  it('Decline needs 20 characters, saves, ticks the guide and moves to the next person', async () => {
    mount('/g/demo');
    await ready();
    fireEvent.click(screen.getByText('Decline'));
    const send = () => screen.getByText('Send').closest('button') as HTMLButtonElement;
    expect(send().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Why \(20\+ characters\)/), { target: { value: 'too short' } });
    expect(send().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Why \(20\+ characters\)/), { target: { value: 'No dated record of portfolio size' } });
    fireEvent.click(send());
    await waitFor(() => expect(screen.getByText('Candidate 2 of 3')).toBeTruthy());
    expect(screen.getByText('1 of 3 answered')).toBeTruthy();
    expect(within(document.querySelector('.gp-pips') as HTMLElement).getByText('Decline')).toBeTruthy();
    expect(localStorage.getItem('ats_guide_v2_default')).toContain('answer');
  });

  it('answers everyone, then offers Change', async () => {
    mount('/g/demo');
    await ready();
    for (const n of [1, 2, 3]) {
      fireEvent.click(primary()[0]);
      await waitFor(() => expect(text()).toContain(n < 3 ? `${n} of 3 answered` : 'All 3 answered'));
    }
    expect(primary().length).toBe(0);
    fireEvent.click(screen.getByText('Change'));
    expect(primary()[0].textContent).toBe('Approve Candidate');
  });

  it('15 must-haves: Missing first, met ones folded', async () => {
    mount('/g/demo15');
    await ready();
    expect(screen.getByText('Missing')).toBeTruthy();
    expect(screen.getAllByTestId('musthave').length).toBe(6);
    fireEvent.click(screen.getByText('9 met'));
    expect(screen.getAllByTestId('musthave').length).toBe(15);
  });

  it('Band C approval asks why; a held-back person cannot be picked', async () => {
    mount('/g/demo-mixed');
    await ready();
    const pips = [...document.querySelectorAll<HTMLButtonElement>('.gp-pip')];
    expect(pips.length).toBe(5);
    expect(pips[4].disabled).toBe(true);
    expect(pips[4].textContent).toContain('Held back');
    fireEvent.click(pips[3]);
    fireEvent.click(primary()[0]);
    expect(screen.getByLabelText(/Why \(20\+ characters\)/)).toBeTruthy();
  });

  it('expired link and empty shortlist', async () => {
    mount('/g/expired');
    await waitFor(() => expect(screen.getByText('Link expired')).toBeTruthy(), { timeout: 3000 });
    expect(text()).toContain('Sent by');
    expect(primary().length).toBe(0);
    cleanup();
    mount('/g/demo-empty');
    await waitFor(() => expect(screen.getByText('No one on this shortlist')).toBeTruthy(), { timeout: 3000 });
  });

  it('Silico: split body, anonymised rail, no vendor words, no dollar sign', async () => {
    localStorage.setItem('mock_tenant', 'silico');
    mount('/g/demo');
    await ready();
    expect(document.querySelector('.gp-split [data-testid="list"]')).toBeTruthy();
    expect(screen.getAllByTestId('row').length).toBe(3);
    expect(screen.getByText('Codility: 92/100 (PASS)')).toBeTruthy();
    expect(screen.getByText('English: C1 Client-Ready')).toBeTruthy();
    expect(primary()[0].textContent).toBe('Request Interview');
    expect(text()).toContain('Silico Talent Platform');
    expect(text()).not.toMatch(/Pragmati|TalentFlow|HCM|\$/);
    fireEvent.click(screen.getByText('Pass'));
    expect(screen.getByPlaceholderText('1-line tech reason')).toBeTruthy();
  });

  it('same DOM outside the body on both tenants', async () => {
    const shape = (el: Element): unknown => [el.tagName, [...el.children].filter((c) => c.tagName !== 'svg' && (c as HTMLElement).dataset.testid !== 'guest-body').map(shape)];
    mount('/g/demo');
    await ready();
    const carbon = JSON.stringify(shape(document.querySelector('.gp') as Element));
    cleanup();
    localStorage.setItem('mock_tenant', 'silico');
    mount('/g/demo');
    await ready();
    expect(JSON.stringify(shape(document.querySelector('.gp') as Element))).toBe(carbon);
  });
});
