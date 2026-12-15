// Types for the talent pool screen (GET /api/pool). Owned by the pool group.
import type { Band } from './types';

export type LockStatus = 'AVAILABLE' | 'SOFT_LOCKED' | 'HARD_LOCKED' | 'PLACED';
/** Status filter keys: the four lock states plus bench roll-offs (bench is a date, not a lock). */
export type PoolStatus = 'available' | 'soft_locked' | 'hard_locked' | 'placed' | 'bench';

export interface PoolPod { id: string; name: string; demands: number; engineers: number }
export interface PoolSeen { job_id: string; job_title: string; pod: string | null; score: number; band: Band }
export interface PoolLock { status: LockStatus; pod: string | null; since: string | null; blocks?: boolean }
/** One demand the viewer may see this person submitted to, with the steps reached and when (null: no time kept). */
export interface PoolStage { job_id: string; job_title: string; pod: string | null; status: string; steps: { status: string; at: string | null }[] }
export interface PoolItem {
  candidate_id: string;
  cv_id: string;
  /** `Engineer #NN`, or a name where the tenant shows names. */
  ref: string;
  role: string;
  years: number | null;
  skills: string[];
  source: string;
  agency_owned_until: string | null;
  bench_rolloff_date: string | null;
  lock: PoolLock;
  seen_in: PoolSeen[];
  stages?: PoolStage[];
}
export interface PoolPage {
  total: number;
  counts: Record<PoolStatus, number>;
  pods: PoolPod[];
  items: PoolItem[];
}
export interface PoolQuery { q?: string; pod?: string; status?: PoolStatus; limit?: number; offset?: number }
