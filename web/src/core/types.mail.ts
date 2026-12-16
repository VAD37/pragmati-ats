// Review email shapes (docs/ux/v2-api.md, "Review email").
import type { Delivery } from './types.flow';

/** POST /api/shortlists/{sid}/mail-preview: the email before any link exists; its links carry the placeholder key `preview`. */
export interface MailPreview { subject: string; text: string; html: string; audience: string | null; blind: boolean }
export interface MailPreviewBody { audience: string; blind: boolean; expiry_hours: 24 | 48 | 72 }
/** GET /api/shortlists/{sid}/links/{lid}/mail: the current draft or archived email. The key shows as `mask` (`abc…`). */
export interface LinkMail {
  link_id: string | number; audience: string; subject: string; text: string; html: string;
  /** What stands for the key in `text` and `html`. */
  mask: string | null;
  /** false: no stored copy (a seeded link): rendered again from today's data. */
  stored: boolean; delivery: Delivery;
  status: 'active' | 'expired' | 'revoked';
}
