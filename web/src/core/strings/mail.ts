// Copy for the review email surfaces (contract Q): send-modal preview, the sent email drawer. en and vi carry the same keys.
// Voice (contract A): a title plus bare facts. The email body itself comes from tenant config, not from here.
import { byLang } from './lang';

export const en = {
  preview: 'Preview email',
  hidePreview: 'Hide preview',
  view: 'View email',
  subject: 'Subject',
  drawerTitle: (audience: string) => `Email · ${audience}`,
  notStored: 'Link not stored here',
  loadErr: 'Email did not load',
  frameTitle: (audience: string) => `Email to ${audience}`,
  done: 'Done',
};
export const vi: typeof en = {
  preview: 'Xem trước email',
  hidePreview: 'Ẩn xem trước',
  view: 'Xem email',
  subject: 'Tiêu đề',
  drawerTitle: (audience: string) => `Email · ${audience}`,
  notStored: 'Liên kết không lưu ở đây',
  loadErr: 'Không tải được email',
  frameTitle: (audience: string) => `Email gửi ${audience}`,
  done: 'Xong',
};
export const MAIL = byLang(en, vi);
