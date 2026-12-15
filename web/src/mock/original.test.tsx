// Original file tab (ux2-file): mock PDF is a valid PDF, the evidence payload carries `file`, one row shows the absent state.
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { api } from '../core/api';
import { OriginalFile } from '../core/screens/evidence/OriginalFile';
import { makePdf } from './files';
import { mockOriginal } from './index';

describe('original file (mock)', () => {
  beforeEach(async () => {
    localStorage.clear(); localStorage.setItem('mock_tenant', 'default'); await api.reset(); await api.setRole('recruiter');
    (URL as unknown as { createObjectURL: (b: Blob) => string }).createObjectURL = () => 'blob:mock';
    (URL as unknown as { revokeObjectURL: (u: string) => void }).revokeObjectURL = () => undefined;
  });
  afterEach(cleanup);

  it('builds a small valid PDF with a matching xref', () => {
    const pdf = new TextDecoder().decode(makePdf('Nguyễn Thị Lan', ['Credit analyst (5 years)']));
    expect(pdf.startsWith('%PDF-1.4')).toBe(true);
    expect(pdf.trimEnd().endsWith('%%EOF')).toBe(true);
    const start = Number(/startxref\n(\d+)/.exec(pdf)?.[1]);
    expect(pdf.slice(start, start + 4)).toBe('xref');
    expect(pdf).toContain('(Nguyen Thi Lan)');
    expect(pdf.length).toBeLessThan(50_000);
  });

  it('first row has a PDF, one row has none', async () => {
    const first = await api.evidence('cv-01', 'job-1');
    expect(first.file).toMatchObject({ available: true, mime: 'application/pdf' });
    expect(mockOriginal('cv-01')?.type).toBe('application/pdf');
    const ranked = await api.ranked('job-1');
    const files = await Promise.all(ranked.rows.map((r) => api.evidence(r.cv_id, 'job-1')));
    expect(files.some((e) => e.file?.available === false)).toBe(true);
  });

  it('renders a PDF in a frame and a text file as a document', async () => {
    const pdf = await api.evidence('cv-01', 'job-1');
    render(<OriginalFile cvId="cv-01" file={pdf.file!} />);
    await waitFor(() => expect(document.querySelector('iframe.ev-orig-frame')).not.toBeNull());
    expect(document.querySelector('iframe')?.getAttribute('src')).toMatch(/^blob:/);  // our typed blob, never the raw response
    expect(screen.getByRole('button', { name: /Open in new tab/ })).toBeTruthy();
    cleanup();
    const txt = await api.evidence('cv-03', 'job-1');
    expect(txt.file?.mime).toMatch(/^text\/plain/);
    render(<OriginalFile cvId="cv-03" file={txt.file!} />);
    await waitFor(() => expect(document.querySelector('.ev-orig-doc')?.textContent).toContain('Le Hoang Nam'));
  });
});
