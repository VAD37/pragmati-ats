// Copy for the review email surfaces (contract Q): send-modal preview, the sent email drawer. en and vi carry the same keys.
// Voice (contract A): a title plus bare facts. The email body itself comes from tenant config, not from here.
import { byLang } from './lang';

export const en = {
  preview: 'Preview email',
  hidePreview: 'Hide preview',
  view: 'View email',
  to: 'To',
  subject: 'Subject',
  copySubject: 'Copy subject',
  copyBody: 'Copy body',
  subjectCopied: 'Subject copied',
  bodyCopied: 'Body copied',
  copyFailed: 'Copy failed',
  createLinks: 'Create links',
  linksReady: 'Links ready',
  linkReady: 'Link ready',
  demo: 'Demo · no email sent',
  drawerTitle: (audience: string) => `Email · ${audience}`,
  notStored: 'Link unavailable here',
  historical: 'Email preview only',
  loadErr: 'Email did not load',
  frameTitle: (audience: string) => `Email to ${audience}`,
  done: 'Done',
};
export const vi: typeof en = {
  preview: 'Xem trước email',
  hidePreview: 'Ẩn xem trước',
  view: 'Xem email',
  to: 'Người nhận',
  subject: 'Tiêu đề',
  copySubject: 'Chép tiêu đề',
  copyBody: 'Chép nội dung',
  subjectCopied: 'Đã chép tiêu đề',
  bodyCopied: 'Đã chép nội dung',
  copyFailed: 'Không chép được',
  createLinks: 'Tạo liên kết',
  linksReady: 'Liên kết sẵn sàng',
  linkReady: 'Liên kết sẵn sàng',
  demo: 'Bản mẫu · chưa gửi email',
  drawerTitle: (audience: string) => `Email · ${audience}`,
  notStored: 'Liên kết không khả dụng',
  historical: 'Chỉ xem trước email',
  loadErr: 'Không tải được email',
  frameTitle: (audience: string) => `Email gửi ${audience}`,
  done: 'Xong',
};
export const MAIL = byLang(en, vi);
