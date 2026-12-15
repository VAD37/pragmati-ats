// Calls for the send → review → decide → next-step flow. Shapes: docs/ux/v2-api.md.
import { MOCK, get, post } from './api';
import type { Decision, FlowJob, FlowLink, FlowShortlist, MoveReply, OfferReply, SendBody, SendReply, ShortlistSummary, StepBody, SubmittalStatus } from './types.flow';

export const flow = {
  /** Sent shortlists, newest first. `all` also lists ones with no link yet. */
  shortlists: (all = false) => get<ShortlistSummary[]>(`/api/shortlists${all ? '?all=1' : ''}`),
  shortlist: (id: string) => get<FlowShortlist>(`/api/shortlists/${id}`),
  /** One link per reviewer; the mock mail port delivers it. */
  send: (sid: string, body: SendBody) => post<SendReply>(`/api/shortlists/${sid}/links`, body),
  revoke: (id: string | number) => post<FlowLink>(`/api/links/${id}/revoke`),
  /** One step. A forward step takes its data (`step`: interview time, offer) and needs every reviewer's approval (409 `not_approved`). */
  move: (submittalId: number, status: SubmittalStatus, reason?: string, step?: StepBody) => post<MoveReply>(`/api/submittals/${submittalId}/status`, { status, ...(reason ? { reason } : {}), ...(step ?? {}) }),
  /** Reopen a reviewer's hold for one person and mail them the note. */
  askAgain: (sid: string, ref: string, audience: string, note: string) => post<{ ref: string; decisions: Decision[] }>(`/api/shortlists/${sid}/ask-again`, { ref, audience, note }),
  /** Change the offer amount (tenants whose offer takes an amount). After the relock reviewer approved, it reopens that approval. */
  editOffer: (submittalId: number, amount: number) => post<OfferReply>(`/api/submittals/${submittalId}/offer`, { amount }),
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
