// Calls for the send → review → decide → next-step flow. Shapes: docs/ux/v2-api.md.
import { MOCK, get, post } from './api';
import type { FlowJob, FlowLink, FlowShortlist, MoveReply, SendBody, SendReply, ShortlistSummary, SubmittalStatus } from './types.flow';

export const flow = {
  /** Sent shortlists, newest first. `all` also lists ones with no link yet. */
  shortlists: (all = false) => get<ShortlistSummary[]>(`/api/shortlists${all ? '?all=1' : ''}`),
  shortlist: (id: string) => get<FlowShortlist>(`/api/shortlists/${id}`),
  /** One link per reviewer; the mock mail port delivers it. */
  send: (sid: string, body: SendBody) => post<SendReply>(`/api/shortlists/${sid}/links`, body),
  revoke: (id: string | number) => post<FlowLink>(`/api/links/${id}/revoke`),
  move: (submittalId: number, status: SubmittalStatus, reason?: string) => post<MoveReply>(`/api/submittals/${submittalId}/status`, reason ? { status, reason } : { status }),
  job: (id: string) => get<FlowJob>(`/api/jobs/${id}`),
  /** One more message to a reviewer who still owes an answer. 409 inside the hour after the last one. */
  remind: (sid: string, linkId: string | number) => post<FlowLink>(`/api/shortlists/${sid}/links/${linkId}/remind`),
  /** Revoke a reviewer's link and mail a new one to the same address. The reply carries the new `url` once. */
  reissue: (id: string | number) => post<FlowLink>(`/api/links/${id}/reissue`, {}),
  /** The link audit as CSV text: one row per link event (sent, delivered, opened, answered, reminded, revoked, expired). */
  linkAudit: (sid: string): Promise<string> => csvText(`/api/shortlists/${sid}/link-audit.csv`),
  /** The decision trail as CSV text: one line per person and reviewer. */
  exportCsv: async (sid: string): Promise<string> => {
    const path = `/api/shortlists/${sid}/export?format=csv`;
    if (MOCK) return String(await (await import('../mock')).handle('GET', path));
    const r = await fetch(path, { credentials: 'same-origin' });
    if (!r.ok) throw Object.assign(new Error(`export failed (${r.status})`), { status: r.status });
    return r.text();
  },
};

async function csvText(path: string): Promise<string> {
  if (MOCK) return String(await (await import('../mock')).handle('GET', path));
  const r = await fetch(path, { credentials: 'same-origin' });
  if (!r.ok) throw Object.assign(new Error(`export failed (${r.status})`), { status: r.status });
  return r.text();
}
