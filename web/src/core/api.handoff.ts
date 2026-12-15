// API calls owned by the hand-off group: what each downstream system did with a placed person.
import { get, post } from './api';
import type { Handoff, HandoffPage } from './types.handoff';

export const handoffApi = {
  /** GET /api/handoffs */
  list: () => get<HandoffPage>('/api/handoffs'),
  /** POST /api/handoffs/{id}/retry: a failed hand-off goes again. Replies with the row as it is now. */
  retry: (id: number) => post<Handoff>(`/api/handoffs/${id}/retry`),
};
