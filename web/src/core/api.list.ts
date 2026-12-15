// API calls owned by the list screen group. Shapes: docs/ux/v2-api.md.
import { get, post } from './api';
import type { ListJob, PoolRun } from './types.list';

export const listApi = {
  job: (id: string) => get<ListJob>(`/api/jobs/${id}`),
  /** Rank the CVs already held against this job. Poll GET /api/runs/{run_id}. */
  scorePool: (id: string) => post<PoolRun>(`/api/jobs/${id}/score-pool`),
};
