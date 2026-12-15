// Guest page payload extras (UX v2, group G). All optional: the page falls back to the score parts when a field is absent.
import type { GuestAnswer, Line, Verdict } from './types';

/** One must-have as the reviewer reads it: the criterion, the verdict, the CV line that supports it. */
export interface GuestMustHave { id: string; text: string; verdict: Verdict; quote?: string | null; line_id?: string | null }
export interface GuestFacts {
  years?: { have: number; asked?: number | null };
  skills?: { met: number; total: number };
  nice?: { met: number; total: number };
}
export interface GuestProfileExtra {
  /** Role line beside the alias (`Engineer #01 — Staff Go/K8s Engineer`). Never a name or an employer. */
  role?: string | null;
  must_haves?: GuestMustHave[];
  facts?: GuestFacts;
  /** Server-redacted CV lines or, for always-blind tenants, the blind profile lines. Never raw text. */
  cv_lines?: Line[];
  ingest?: 'complete' | 'partial' | 'failed' | 'needs_ocr' | string;
  ingest_pages?: number; ingest_pages_total?: number; ingest_chars?: number;
  masked_count?: number;
  codility?: { score: number; passed: boolean } | null;
  english?: string | null;
  availability?: 'available' | 'bench' | string | null;
  /** The answer this link already holds for the person, if any. */
  answer?: GuestAnswer | null;
  erased?: boolean;
}
export interface GuestExtra {
  /** Who the link was prepared for (the link's `audience`); null on a link made without recipients. */
  audience?: string | null;
}
/** Body arrangement of the guest page, from tenant config. */
export type GuestLayout = 'packet' | 'split';
/** 410 / 404 detail of a dead link. */
export interface GuestGone { status?: string | null; at?: string | null; sender_unit?: string | null; sender_role?: string | null }
