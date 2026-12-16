// Pure helpers for the ranked list: what a row may show (contract C4, H3, H9) and a small list window (DS 4.3: at most 50 DOM rows).
import { useCallback, useState, type UIEvent } from 'react';
import type { Band, Lock } from './types';
import { S } from './strings';
import type { ListRow } from './types.list';
import { isKw } from './util';

export const BANDS: Band[] = ['A', 'B', 'C', 'D'];
export const bandOf = (r: ListRow): Band => r.overridden_band ?? r.band;
export const noText = (r: ListRow): boolean => r.screened_by === 'needs_person' || r.flags.includes('needs_ocr') || r.ingest === 'needs_ocr' || r.ingest === 'failed';
/** Manipulation finding that nobody has decided yet. */
export const hasFinding = (r: ListRow): boolean => r.integrity?.status === 'flagged' || r.second_pass?.integrity?.status === 'flagged';
export const isFlagged = (r: ListRow): boolean => hasFinding(r) && !(r.integrity?.reviewed ?? r.second_pass?.integrity?.reviewed);
export const isBench = (r: ListRow): boolean => r.flags.includes('bench') || /bench/.test(r.source_type) || !!r.bench_rolloff_date;
export const isLocked = (r: ListRow): boolean => !!r.lock || r.flags.includes('pod_lock');
/** Another pod holds this person: no tick, no send, no move to finalist here (contract S2). */
export const lockBlocks = (r: { lock?: Lock | null }): boolean => !!r.lock?.blocks;
/** The one lock chip, three words at most: never the pod, demand or client (contract S2). */
export function lockLabel(l?: { status?: string; blocks?: boolean } | null): string {
  const s = (l?.status ?? '').toUpperCase();
  if (s === 'PLACED') return S.lockPlaced;
  if (s === 'HARD_LOCKED') return S.lockOffer;
  if (s === 'SOFT_LOCKED') return l?.blocks ? S.lockFinalist : S.lockFinalistSoft;
  return S.tagLocked;
}
export const codilityFail = (r: ListRow): boolean => r.flags.includes('assessment_failed');

const BLOCKING = ['assessment_failed', 'pod_lock', 'needs_ocr', 'duplicate'];
/** Band A rows arrive ticked. Locked, held, flagged and keyword-scored rows never do (H9). */
export const preTick = (r: ListRow): boolean =>
  !isKw(r) && !noText(r) && bandOf(r) === 'A' && !isFlagged(r) && r.integrity?.reviewed?.decision !== 'confirmed' &&
  !isLocked(r) && !r.held && !r.flags.some((f) => BLOCKING.includes(f));

/** Years in the role, one figure everywhere: the scorer's relevant years from "16.4 years Java (8 asked)", one decimal (same as the evidence line and the reviewer page). */
export const yearsRe = /(\d+(?:\.\d+)?)\s*years?\b[^·(]*\(\s*(\d+(?:\.\d+)?)\s*asked\)/i;
export function yearsOf(r: ListRow): number | null {
  const m = yearsRe.exec(r.reason ?? '');
  return m ? Math.round(Number(m[1]) * 10) / 10 : null;
}
export const missingOf = (r: ListRow): number => r.must_haves.filter((v) => v !== 'met').length;

export type TagKind = 'years' | 'missing' | 'agency' | 'internal' | 'bench' | 'locked' | 'codility';
export interface RowTag { kind: TagKind; n?: number; title?: string }
/** At most three tags, in the contract order: years, missing must-haves, one source or state tag. */
export function rowTags(r: ListRow, bench: boolean): RowTag[] {
  const out: RowTag[] = [];
  if (noText(r)) return out;
  const y = yearsOf(r);
  if (y != null) out.push({ kind: 'years', n: y });
  const miss = missingOf(r);
  if (miss > 0 && !lockBlocks(r)) out.push({ kind: 'missing', n: miss }); // a held person cannot be sent: the fit detail waits in the pane (row ≤ 10 words)
  if (lockBlocks(r)) out.push({ kind: 'locked', title: r.lock?.message });
  else if (codilityFail(r)) out.push({ kind: 'codility', title: r.codility ? `Codility: ${r.codility.score}/100` : undefined });
  else if (isLocked(r)) out.push({ kind: 'locked', title: r.lock?.message });
  else if (isBench(r)) out.push({ kind: bench ? 'bench' : 'internal', title: r.bench_rolloff_date });
  else if (/agency/.test(r.source_type) || r.agency) out.push({ kind: 'agency', title: [r.agency, r.owned_until].filter(Boolean).join(' · ') || undefined });
  return out.slice(0, 3);
}

/** The second AI check put this person in another band. */
export const scoresDiffer = (r: ListRow): boolean => r.second_pass?.status === 'done' && !!r.second_pass.band && !noText(r) && r.second_pass.band !== bandOf(r);

export type FlagKind = 'manipulation' | 'scores_differ' | 'partial' | 'duplicate' | 'band_changed' | 'approved' | 'hold' | 'declined' | 'interview' | 'pass' | 'sent';
export interface RowFlag { kind: FlagKind; tone: 'warn' | 'lock' | 'info'; title?: string }
/** The one flag a row may carry: the first match wins. Everything else shows in the pane. */
export function rowFlag(r: ListRow, was?: string): RowFlag | null {
  if (isFlagged(r)) return { kind: 'manipulation', tone: 'warn' };
  if (scoresDiffer(r)) return { kind: 'scores_differ', tone: 'warn', title: `${bandOf(r)} → ${r.second_pass?.band}` };
  if (r.ingest === 'partial') return { kind: 'partial', tone: 'warn' };
  if (r.flags.includes('duplicate')) return { kind: 'duplicate', tone: 'info', title: r.duplicate_note ?? undefined };
  if (r.overridden_band && r.overridden_band !== (r.original_band ?? r.band)) return { kind: 'band_changed', tone: 'info', title: `${r.original_band ?? r.band} → ${r.overridden_band}` };
  if (was && !isKw(r) && was !== bandOf(r)) return { kind: 'band_changed', tone: 'info', title: `${was} → ${bandOf(r)}` };
  const a = r.answer?.action ?? '';
  if (/approve/i.test(a)) return { kind: 'approved', tone: 'info' };
  if (/interview/i.test(a)) return { kind: 'interview', tone: 'info' };
  if (/hold/i.test(a)) return { kind: 'hold', tone: 'info' };
  if (/decline/i.test(a)) return { kind: 'declined', tone: 'info' };
  if (/pass/i.test(a)) return { kind: 'pass', tone: 'info' };
  return null;
}

export const bandCounts = (rows: ListRow[]): Record<Band, number> => {
  const c: Record<Band, number> = { A: 0, B: 0, C: 0, D: 0 };
  rows.forEach((r) => { c[noText(r) ? 'D' : bandOf(r)] += 1; });
  return c;
};

/** Which slice of a fixed-height list to draw: at most `max` rows around the scroll position. */
export function windowOf(total: number, rowH: number, scrollTop: number, viewH: number, max = 50): { start: number; end: number; padTop: number; padBottom: number } {
  if (total <= max) return { start: 0, end: total, padTop: 0, padBottom: 0 };
  const visible = Math.ceil(viewH / rowH);
  const over = Math.max(0, Math.floor((max - visible) / 2));
  const start = Math.max(0, Math.min(total - max, Math.floor(scrollTop / rowH) - over));
  const end = Math.min(total, start + max);
  return { start, end, padTop: start * rowH, padBottom: (total - end) * rowH };
}
export function useWindow(total: number, rowH: number, max = 50) {
  const [pos, setPos] = useState({ top: 0, h: 600 });
  const onScroll = useCallback((e: UIEvent<HTMLElement>) => {
    const el = e.currentTarget;
    setPos((p) => (Math.abs(p.top - el.scrollTop) < rowH && p.h === el.clientHeight ? p : { top: el.scrollTop, h: el.clientHeight }));
  }, [rowH]);
  return { ...windowOf(total, rowH, pos.top, pos.h, max), onScroll };
}
