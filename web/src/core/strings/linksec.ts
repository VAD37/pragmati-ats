// Copy for the link security line on Shortlists (contract R). One owner per file; en and vi carry the same keys.
// Voice (contract A): bare facts. Status line ≤ 6 words, button ≤ 3, toast ≤ 3.
import { byLang } from './lang';

export const en = {
  readOnly: 'Read-only',
  thisShortlist: 'this shortlist',
  expires: (t: string) => `expires ${t}`,
  viewTip: (blind: boolean) => `${blind ? 'Blind' : 'Named'} view · read, answer`,
  opened: (n: number, t: string) => `Opened ${n} · last ${t}`,
  notOpened: 'Not opened',
  refused: (k: number) => `${k} refused`,
  refusedTip: 'Tries after revoke, expiry or out of scope',
  reissue: 'Reissue',
  reissueTip: 'New link mailed · old one revoked',
  reissued: 'Old link revoked',
  audit: 'Link audit',
  auditFailed: 'Export failed',
  failed: 'Not saved',
};

export const vi: typeof en = {
  readOnly: 'Chỉ xem',
  thisShortlist: 'danh sách này',
  expires: (t: string) => `hết hạn ${t}`,
  viewTip: (blind: boolean) => `${blind ? 'Ẩn danh' : 'Có tên'} · xem, trả lời`,
  opened: (n: number, t: string) => `Đã mở ${n} · lần cuối ${t}`,
  notOpened: 'Chưa mở',
  refused: (k: number) => `${k} lần bị chặn`,
  refusedTip: 'Lần mở sau khi thu hồi, hết hạn hoặc ngoài phạm vi',
  reissue: 'Cấp lại',
  reissueTip: 'Gửi liên kết mới · liên kết cũ bị thu hồi',
  reissued: 'Đã thu hồi cũ',
  audit: 'Nhật ký liên kết',
  auditFailed: 'Xuất thất bại',
  failed: 'Chưa lưu',
};

export const LINKSEC = byLang(en, vi);
