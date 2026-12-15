// Types for the hand-off screen (GET /api/handoffs). Owned by the hand-off group.
export type HandoffState = 'sent' | 'held' | 'failed' | 'queued';
export interface Handoff {
  id: number;
  submittal_id: number;
  candidate_id: number;
  /** A name, or `Engineer #NN` on a blind tenant. */
  who: string;
  job_id: string;
  job_title: string;
  pod_id: string | null;
  /** The requisition or demand the downstream systems know the job by (REQ-..., DMD-...), else the job id. */
  position_ref: string;
  person_ref: string | null;
  system: string | null;
  state: HandoffState;
  attempts: number;
  at: string;
  /** The receiver's own reference (PS-0001, ERP-PL-0001) once it took the hire. */
  ref: string | null;
  /** The receiver's last answer while held or failed. */
  error: string | null;
}
export interface HandoffPage {
  system: string | null;
  /** Where jobs come from (PeopleCore, ERP), for the position tag's title. */
  source: string | null;
  locked: boolean;
  counts: Record<HandoffState, number>;
  items: Handoff[];
}
