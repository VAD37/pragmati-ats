import type { Band, Verdict } from './types';
import { BAND_TEXT } from './strings';

export function bandFromScore(score: number): Band {
  if (score >= 80) return 'A';
  if (score >= 55) return 'B';
  if (score >= 30) return 'C';
  return 'D';
}
export const BAND_LABEL: Record<Band, string> = BAND_TEXT;

/** "p1.L14" -> "p.1 · L14" */
export function spanLabel(lineId: string): string {
  const m = /^p(\d+)\.L(\d+)$/i.exec(lineId);
  return m ? `p.${m[1]} · L${m[2]}` : lineId;
}
export function usd(n: number | null | undefined, digits = 2): string {
  return n == null ? '--' : `$${n.toFixed(digits)}`;
}
/** "1 CV", "2 CVs". */
export function plural(n: number, one: string, many = `${one}s`): string { return `${n} ${n === 1 ? one : many}`; }
/** Round to one decimal and drop a trailing .0: 8.333 -> "8.3", 8 -> "8". */
export function num1(n: number): string { return String(Math.round(n * 10) / 10); }
/** Money for small amounts: cents under $10 ("$0.02", "$1.00"), whole dollars above. */
export function money(n: number | null | undefined): string { return n == null ? '--' : n < 10 ? `$${n.toFixed(2)}` : `$${Math.round(n)}`; }
export function pct(n: number | null | undefined): string {
  return n == null ? '--' : `${(n <= 1 ? n * 100 : n).toFixed(0)}%`;
}
export function countdown(expiresAt: string, now = Date.now()): string {
  const ms = new Date(expiresAt).getTime() - now;
  if (!(ms > 0)) return 'expired';
  const h = Math.floor(ms / 3_600_000);
  const m = Math.floor((ms % 3_600_000) / 60_000);
  return `${h}h ${String(m).padStart(2, '0')}m`;
}
export function ictTime(iso: string): string {
  const d = new Date(new Date(iso).getTime() + 7 * 3_600_000);
  if (isNaN(d.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(d.getUTCSeconds())}`;
}
export function mustCounts(v: Verdict[]): { met: number; total: number } {
  return { met: v.filter((x) => x === 'met').length, total: v.length };
}
export function partLabel(part: string): string {
  const map: Record<string, string> = { must_haves: 'Must-have coverage', years: 'Years of experience', skills: 'Skills coverage', nice: 'Nice-to-haves' };
  return map[part] ?? part;
}
export function absUrl(u: string): string {
  return /^https?:/i.test(u) ? u : `${window.location.origin}${u.startsWith('/') ? '' : '/'}${u}`;
}
/** "86 · A · 4/5 must-haves" -> "4/5 must-haves" (score and band are already in the Band column). */
export function stripReason(r: string): string {
  return r.replace(/^\s*\d{1,3}\s*·\s*(?:[A-D]\b[^·]*)?·\s*/, '');
}

/** Scored by keyword rules (any cause): the band shows, the number never does. */
export const isKw = (r: { keyword_only?: boolean; screened_by?: string }): boolean => r.keyword_only ?? r.screened_by === 'rules_only';
/** Keyword-only because AI was off or failing (rescore helps), not because the AI was unsure of this CV (low_confidence, refusal): the shell's "AI scoring is back" count. */
export const isOutageKw = (r: { keyword_only?: boolean; screened_by?: string; fallback_reason?: string | null }): boolean =>
  isKw(r) && ['ai_off', 'ai_timeout', 'ai_error', 'ai_quota', 'budget'].includes(r.fallback_reason ?? '');
/** Evidence pane only: keyword points rounded to the nearest 5. */
export const round5 = (n: number): number => Math.round(n / 5) * 5;

/** Plain-words summary of what a blind profile hid, for the person who receives the link. */
export function hiddenSummary(removed: Record<string, number>): string {
  const out = ['Names, contact details and pay are hidden.'];
  if ((removed.employers ?? 0) > 0) out.push('Past employers are shown under a generic name.');
  if ((removed.injection_lines ?? 0) > 0) out.push('Text in the CV that tried to instruct the screening AI was removed.');
  if ((removed.header_footer_lines ?? 0) > 0 || (removed.pdf_meta_fields ?? 0) > 0) out.push('Page headers, footers and file properties were removed.');
  return out.join(' ');
}

/** Finding line ref "p1 L12" (or "p1.L12") -> CV line id "p1.L12". */
export function refToLineId(ref: string): string {
  const m = /^p(\d+)[\s.]*L(\d+)$/i.exec(ref.trim());
  return m ? `p${m[1]}.L${m[2]}` : ref;
}

/** "claude-sonnet-5-5" -> "Sonnet". Unknown ids are shown as given. */
export function shortModel(model: string | undefined): string {
  const m = /(haiku|sonnet|opus)/i.exec(model ?? '');
  return m ? m[1][0].toUpperCase() + m[1].slice(1).toLowerCase() : (model ?? 'AI');
}

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** DS 2.5: every timestamp reads "12 Dec 2026, 14:35 ICT"; `title` carries ISO-8601 UTC. Use: <time {...fmtTime(iso)} /> or fmtTime(iso).text. */
export function fmtTime(iso: string | number | Date | null | undefined): { text: string; title: string; dateTime: string; children: string } {
  const d = iso == null ? new Date(NaN) : new Date(iso);
  if (isNaN(d.getTime())) return { text: '--', title: '', dateTime: '', children: '--' };
  const t = new Date(d.getTime() + 7 * 3_600_000);
  const p = (n: number) => String(n).padStart(2, '0');
  const text = `${p(t.getUTCDate())} ${MON[t.getUTCMonth()]} ${t.getUTCFullYear()}, ${p(t.getUTCHours())}:${p(t.getUTCMinutes())} ICT`;
  const utc = d.toISOString().replace(/\.\d{3}Z$/, 'Z');
  return { text, title: utc, dateTime: utc, children: text };
}
/** DS 2.5: VND with dot thousands separators, "1.450.000.000 ₫". */
export function fmtVnd(n: number | null | undefined): string {
  return n == null || isNaN(n) ? '--' : `${Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.')} ₫`;
}
