// Calls for the send → review → decide → next-step flow. Shapes: docs/ux/v2-api.md.
import { get, post } from './api';
import type { FlowJob, FlowLink, FlowShortlist, MoveReply, SendBody, SendReply, ShortlistSummary, SubmittalStatus } from './types.flow';

export const flow = {
  /** Sent shortlists, newest first. `all` also lists ones with no link yet. */
  shortlists: (all = false) => get<ShortlistSummary[]>(`/api/shortlists${all ? '?all=1' : ''}`),
  shortlist: (id: string) => get<FlowShortlist>(`/api/shortlists/${id}`),
  /** One link per reviewer; the mock mail port delivers it. */
  send: (sid: string, body: SendBody) => post<SendReply>(`/api/shortlists/${sid}/links`, body),
  revoke: (id: string | number) => post<FlowLink>(`/api/links/${id}/revoke`),
  move: (submittalId: number, status: SubmittalStatus) => post<MoveReply>(`/api/submittals/${submittalId}/status`, { status }),
  job: (id: string) => get<FlowJob>(`/api/jobs/${id}`),
};
