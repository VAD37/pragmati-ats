// New job form state and its mapping to the API shapes (docs/ux/v2-api.md). No UI here.
import type { Job } from '../../types';
import type { Criteria, CriterionDraft, Draft, DraftSource, NewJobBody, SourceBudget } from '../../types.jobs';
import { placeReason } from '../../api.jobs';

export interface Line { key: number; text: string; keywords: string[]; /** keywords still follow the text (a line the user added) */ auto: boolean }
export interface Form {
  title: string; unit: string; years: string; roleFamily: string;
  must: Line[]; nice: Line[]; skills: string[];
  source: DraftSource; copiedTitle: string | null; jdText: string;
  /** Position budget in VND, client-side only: `POST /api/jobs` has no budget field (docs/ux/v2-api.md). */
  budgetVnd?: number;
  /** Set when the job came from the tenant's job source: the ref is sent as `source_ref` (one import per ref). */
  sourceRef?: string | null;
  /** The source's position budget, for the Position Budget field to prefill (VND per month on the HCM tenant). */
  budget?: SourceBudget | null;
}
/** Preset position-budget bands (DS 2.5 VND); shown only where the tenant names a `position_budget` term. */
export const BUDGET_BANDS_VND = [850_000_000, 1_200_000_000, 1_450_000_000, 1_800_000_000];
export interface Errors { must: Record<number, string>; nice: Record<number, string>; title?: string; years?: string; mustHead?: string; form?: string }
export const NO_ERRORS: Errors = { must: {}, nice: {} };
/** A refusal as one short line for its row. `what` = the protected attribute the server named, `empty` = a line with no text; else the server's first clause. The full reason stays in the row's title. */
export function reasonLine(reason: string): { what?: string; empty?: boolean; text: string } {
  const what = /refers to ([^(".]+?)\s*(\(|\.|$)/.exec(reason)?.[1];
  if (what) return { what, text: reason };
  if (/needs text|no text|empty/i.test(reason)) return { empty: true, text: reason };
  return { text: reason.split(/(?<=[a-z\)])\.\s/)[0].replace(/\.$/, '') };
}
export const errorCount = (e: Errors) => Object.keys(e.must).length + Object.keys(e.nice).length + [e.title, e.years, e.mustHead, e.form].filter(Boolean).length;

let seq = 0;
const STOP = new Set('with from that this have will years year above such and the for our you your their into over under more than least work working experience knowledge strong good'.split(' '));
/** Keywords seeded from a criterion's text; the server fills empty ones the same way. */
export function seedKeywords(text: string): string[] {
  const words = text.toLowerCase().split(/[^\p{L}\p{N}+#.]+/u).map((w) => w.replace(/^\.+|\.+$/g, '')).filter((w) => w.length > 2 && !STOP.has(w) && !/^\d+\+?$/.test(w));
  return [...new Set(words)].slice(0, 3);
}
export const newLine = (text: string, keywords?: string[]): Line => ({ key: ++seq, text, keywords: keywords ?? seedKeywords(text), auto: !keywords });
const lines = (xs: { text: string; keywords?: string[] }[] | undefined): Line[] => (xs ?? []).map((x) => (x.keywords?.length ? newLine(x.text, x.keywords) : newLine(x.text)));

export function formFromDraft(d: Draft, jdText: string, copiedTitle: string | null = null): Form {
  const c = d.criteria;
  return {
    title: d.title || c.title || '', unit: d.unit ?? '', years: String(c.required_years ?? 0), roleFamily: c.role_family || 'other',
    must: lines(c.must_haves), nice: lines(c.nice_to_haves), skills: [...(c.skills ?? [])], source: d.source, copiedTitle, jdText,
  };
}
/** Copy from an existing job, when its criteria came with it. Null when there is nothing to copy. */
export function formFromJob(job: Job): Form | null {
  const c = job.criteria as Partial<Criteria> & { must_haves?: { text: string; keywords?: string[] }[] };
  if (!c?.must_haves?.length) return null;
  return {
    title: job.title, unit: job.unit ?? '', years: String(c.required_years ?? 0), roleFamily: c.role_family || 'other',
    must: lines(c.must_haves), nice: lines(c.nice_to_haves), skills: [...(c.skills ?? [])], source: 'similar', copiedTitle: job.title, jdText: '',
  };
}

/** The POST body, plus which form line each sent criterion came from (to place a refusal). Empty lines are not sent. */
export function toBody(f: Form): { body: NewJobBody; mustKeys: number[]; niceKeys: number[] } {
  const keep = (xs: Line[]) => xs.filter((l) => l.text.trim());
  const item = (p: string) => (l: Line, i: number): CriterionDraft => ({ id: `${p}${i + 1}`, text: l.text.trim(), keywords: l.keywords.length ? l.keywords : seedKeywords(l.text) });
  const must = keep(f.must); const nice = keep(f.nice);
  const title = f.title.trim();
  const criteria: Criteria = { title, role_family: f.roleFamily, required_years: Number(f.years) || 0, must_haves: must.map(item('m')), skills: f.skills, nice_to_haves: nice.map(item('n')) };
  return { body: { title, unit: f.unit.trim() || null, criteria, ...(f.jdText ? { jd_text: f.jdText } : {}), ...(f.sourceRef ? { source_ref: f.sourceRef } : {}) }, mustKeys: must.map((l) => l.key), niceKeys: nice.map((l) => l.key) };
}

/** Put each server reason on the line or field it names. */
export function placeErrors(reasons: string[], mustKeys: number[], niceKeys: number[]): Errors {
  const e: Errors = { must: {}, nice: {} };
  for (const r of reasons) {
    const { slot, text } = placeReason(r);
    if ('list' in slot) {
      const key = (slot.list === 'must_haves' ? mustKeys : niceKeys)[slot.index];
      if (key === undefined) e.form = text; else (slot.list === 'must_haves' ? e.must : e.nice)[key] = text;
    } else if (slot.field === 'title') e.title = text;
    else if (slot.field === 'required_years') e.years = text;
    else if (slot.field === 'must_haves') e.mustHead = text;
    else e.form = text;
  }
  return e;
}
