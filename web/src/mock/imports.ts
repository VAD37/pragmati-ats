// Mock of bulk CV import (docs/ux/v2-api.md "Imports"): the job's CV sources, an import as a batch, recent batches.
// Deterministic: fixed waiting counts and three seeded batches, one of them still running (fixed progress).
import type { Batch, ImportSource } from '../core/types.imports';
import type { Run } from '../core/types';
import type { JobsCtx } from './jobs';

type Intake = { enabled: boolean; source_label: string } | undefined;
const LABELS: Record<string, { agency: string; mailbox: string }> = {
  default: { agency: 'Agency portal · Saigon Banking Search (demo)', mailbox: 'HR mailbox (demo)' },
  silico: { agency: 'Agency portal · Delta Tech Staffing (demo)', mailbox: 'HR mailbox (demo)' },
};
const WAITING: Record<string, number> = { jobboard: 11, agency: 30, mailbox: 32 };
const at = (h: number, m: number) => `2026-12-15T${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:00+07:00`;

interface Imported { id: string; source: string; label: string; n: number; started_at: string }
const taken: Record<string, Set<string>> = {}; // tenant:job -> sources already imported
const made: Record<string, Imported[]> = {};

function seeded(labels: Record<string, string>): Batch[] {
  const b = (id: string, source: string, h: number, m: number, total: number, scored: number, duplicates: number, no_text: number, flagged: number, done = total): Batch => ({
    id, source, label: labels[source] ?? source, status: done < total ? 'running' : scored + no_text < total ? 'partial' : 'done', started_at: at(h, m), finished_at: done < total ? null : at(h, m + 2),
    total, done, scored, duplicates, no_text, flagged, failed: done - scored - no_text, cost_usd: 0,
  });
  return [
    b('b-seed-3', 'mailbox', 10, 4, 32, 12, 2, 0, 1, 14),
    b('b-seed-2', 'agency', 9, 12, 30, 29, 3, 1, 2),
    b('b-seed-1', 'upload', 8, 30, 24, 22, 1, 1, 0),
  ];
}

export function seededReceipt(id: string): Run | undefined {
  const b = seeded({}).find((row) => row.id === id);
  if (!b) return undefined;
  return { id, status: b.status as Run['status'], cost_usd: 0, done: b.done, total: b.total, flagged: b.flagged,
    items: Array.from({ length: b.total }, (_, i) => ({
      item_id: i + 1, cv_id: `cv-${i + 1}`, filename: `cv_${i + 1}.pdf`,
      stage: i >= b.done ? 'queued' : i < b.failed ? 'failed' : 'scored',
      ingest: i >= b.done ? 'partial' : i < b.failed ? 'failed' : i < b.failed + b.no_text ? 'needs_ocr' : 'complete',
    })) };
}

export function importsMock(method: string, path: string, b: Record<string, unknown>, ctx: JobsCtx, intake: Intake): unknown {
  const m = /^\/api\/jobs\/([^/]+)\/(import-sources|import|batches)$/.exec(path);
  if (!m) return undefined;
  const [, job, what] = m;
  const key = `${ctx.tenant}:${job}`;
  const l = LABELS[ctx.tenant] ?? LABELS.default;
  const labels: Record<string, string> = { upload: 'Upload', ...(intake?.enabled ? { jobboard: intake.source_label } : {}), ...l }; // agency and mailbox: their own adapters, not the feed switch
  const done = taken[key] ?? (taken[key] = new Set());
  if (what === 'import-sources') {
    const out: ImportSource[] = [{ key: 'upload', label: 'Upload', waiting: null, last_pull_at: at(8, 30) }];
    for (const k of ['jobboard', 'agency', 'mailbox']) if (labels[k]) out.push({ key: k, label: labels[k], waiting: done.has(k) ? 0 : WAITING[k], last_pull_at: done.has(k) ? new Date().toISOString() : null });
    return out;
  }
  if (what === 'batches') {
    const mine: Batch[] = (made[key] ?? []).map((x) => {
      const fin = ctx.runDone(x.id);
      return { id: x.id, source: x.source, label: x.label, status: fin ? 'done' : 'running', started_at: x.started_at, finished_at: fin ? new Date().toISOString() : null,
        total: x.n, done: fin ? x.n : Math.floor(x.n / 2), scored: x.n - 1, duplicates: Math.floor(x.n / 10), no_text: 1, flagged: x.source === 'agency' ? 2 : 1, failed: 0, cost_usd: 0 };
    });
    return [...mine.reverse(), ...seeded(labels)];
  }
  if (method !== 'POST') return undefined;
  if (!['recruiter', 'fde', 'admin'].includes(ctx.role)) throw Object.assign(new Error('forbidden'), { status: 403 });
  const src = String(b.source ?? '');
  if (!labels[src] || src === 'upload') throw Object.assign(new Error('unknown source'), { status: 404 });
  if (done.has(src)) return { batch_id: null, n: 0, source: src };
  const n = WAITING[src];
  const id = ctx.startRun(n);
  done.add(src);
  (made[key] ?? (made[key] = [])).push({ id, source: src, label: labels[src], n, started_at: new Date().toISOString() });
  ctx.emit('cvs.imported', { run_id: id, n, source: labels[src] });
  return { batch_id: id, n, source: src };
}
