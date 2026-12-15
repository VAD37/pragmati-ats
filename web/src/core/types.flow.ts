// Types for the send → review → decide → next-step flow (docs/ux/v2-api.md, "Links, reviewers, decisions, next step").
import type { Job, Row, SendNotice, ShortlistCheck } from './types';

export interface Reviewer { audience: string; email: string }
export interface Delivery { status: 'sent' | 'queued' | 'failed' | 'none' | string; at: string | null }
/** One review link. `url` and `token` come once, in the send reply; later reads give null. */
export interface FlowLink { sla?: LinkSla | null;
  id: string | number; url: string | null; token: string | null; expires_at: string; blind: boolean; status: 'active' | 'revoked' | 'expired' | string;
  audience: string | null; email: string | null; delivery?: Delivery; keyword_only_count?: number;
  /** Link security (docs/ux/v2-api.md "Link security"): what the key may do now, and who used it. */
  scope?: LinkScope; opens?: number; first_opened_at?: string | null; last_opened_at?: string | null; blocked?: number; replaces?: string | number | null;
}
/** `actions` is empty once the link is revoked or expired. */
export interface LinkScope { shortlist_id: string | number; audience: string | null; view: 'blind' | 'named'; actions: ('read' | 'answer')[] }
export interface SendBody { expiry_hours: 24 | 48 | 72; blind: boolean; confirm_keyword_only?: boolean; confirm_unchecked?: boolean; recipients: Reviewer[] }
export type SubmittalStatus = 'SUBMITTED' | 'INTERVIEW_FINAL' | 'OFFER_ACCEPTED' | 'PLACED' | 'WITHDRAWN' | 'REJECTED' | 'CANCELLED';
export interface SendReply {
  links: FlowLink[]; keyword_only_count: number; unchecked_count: number; check?: ShortlistCheck; notices: SendNotice[];
  submittals?: { cv_id: string | number; candidate_id: string | number; submittal_id: number; status: SubmittalStatus }[];
}
/** One reviewer's latest answer for one person. `action: null` = pending. */
/** `decision_hash` is not in the API yet: shown only when a payload carries it. */
export interface Decision { audience: string | null; link_id: string | number; link_status: string; action: string | null; reason: string | null; at: string | null; decision_hash?: string | null;
  /** The answer was reopened: the recruiter asked again after a hold (`note`), or the offer changed after approval. */
  reset?: { kind: 'ask_again' | 'offer_changed' | string; note: string | null; at: string } | null }
/** Hire steps (docs/ux/v2-api.md "Hire steps"). `amount` only for roles that may see salary; else `amount_hidden`. */
export interface Interview { at: string; place: string | null }
export interface Offer { start_date: string | null; amount?: number; currency?: string; period?: string; amount_hidden?: boolean }
export interface StepBody { interview?: { at: string; place?: string }; offer?: { amount?: number; start_date?: string } }
/** Reviewer SLA facts on a link (DS approval graph): reminded, or escalated once past the tenant's threshold without an answer. */
export interface LinkSla { state: 'Auto-Reminder Sent' | 'SLA Escalated' | null; reminded_at: string | null; reminders: number }
export interface Sync { state: 'sent' | 'held' | 'queued' | 'failed' | string; attempts?: number; window_hours?: number }
export interface FlowItem extends Row {
  alias?: string; decisions?: Decision[]; decided?: boolean;
  submittal_id?: number | null; status?: SubmittalStatus | null; next_status?: SubmittalStatus | null; sync?: Sync | null;
  /** The one-line reason typed when the submittal was rejected or withdrawn. */
  exit_reason?: string | null;
  interview?: Interview | null; offer?: Offer | null;
  /** Reviewers who still owe an answer for this person; `frozen`: the offer changed after approval and waits for it again. */
  waiting?: string[]; frozen?: boolean;
}
export interface FlowShortlist {
  id: string; job_id: string; job_title?: string; unit?: string; created_at?: string; sent_at?: string | null; decided_count?: number;
  links: FlowLink[]; items: FlowItem[]; check?: ShortlistCheck;
  /** The highest monthly offer the position-budget port accepts (roles that may see amounts; null otherwise). */
  offer_max?: { amount: number; currency: string } | null;
}
export interface ShortlistSummary {
  id: string; job_id: string; job_title: string; unit?: string; created_at?: string; sent_at: string | null;
  n_items: number; answered: number; decided: number; placed: number;
  /** The job's pod (tenants with pods); people withdrawn since the send (held by another pod), already left out of n_items. */
  pod_id?: string | null; withdrawn?: number;
  reviewers?: { audience: string | null; link_id: string | number; status: string; delivery: string; answered: number }[];
  links: FlowLink[];
}
export interface MoveReply { id: number; status: SubmittalStatus; global_lock_status?: string; next_status: SubmittalStatus | null; moved: boolean; sync: Sync | null; interview?: Interview | null; offer?: Offer | null }
export interface OfferReply { id: number; status: SubmittalStatus; changed: boolean; relocked: string | null; interview: Interview | null; offer: Offer | null; frozen: boolean; waiting: string[] }
export interface Position { id: string; free: number; slots: number }
export type FlowJob = Job & { position?: Position };
