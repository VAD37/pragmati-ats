// Review email calls: preview before send, the sent copy per reviewer. Shapes: docs/ux/v2-api.md, "Review email".
import { get, post } from './api';
import type { LinkMail, MailPreview, MailPreviewBody } from './types.mail';

export const mailApi = {
  /** No link is made, no AI call. */
  preview: (sid: string, body: MailPreviewBody) => post<MailPreview>(`/api/shortlists/${sid}/mail-preview`, body),
  ofLink: (sid: string, linkId: string | number) => get<LinkMail>(`/api/shortlists/${sid}/links/${linkId}/mail`),
};
