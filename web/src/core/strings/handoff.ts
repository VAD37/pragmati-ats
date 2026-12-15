// Copy for the hand-off screen (/handoffs). One owner per file. en and vi carry the same keys; read through HANDOFF at render time.
// Voice (contract A, U): a title plus bare facts. No sentence explains, reassures or instructs.
import { byLang } from './lang';

export const en = {
  title: 'Hand-offs',
  sent: (n: number) => `${n} sent`,
  held: (n: number) => `${n} held`,
  failed: (n: number) => `${n} failed`,
  queued: (n: number) => `${n} queued`,
  locked: (sys: string) => `${sys} locked`,
  lockTip: 'New hand-offs wait',
  colPerson: 'Candidate',
  colJob: 'Job',
  colStatus: 'Status',
  colPosition: 'Position',
  colReceipt: 'Receipt',
  colUpdated: 'Updated',
  state: { sent: 'Sent', queued: 'Queued', held: 'Held', failed: 'Failed' } as Record<string, string>,
  posTip: (src: string) => `Position in ${src}`,
  refTip: (sys: string) => `Reference from ${sys}`,
  tries: (n: number) => `${n} tries`,
  retry: 'Retry',
  tSent: 'Sent',
  tHeld: 'Still held',
  tFailed: 'Retry failed',
  empty: 'No hand-offs yet',
  openShortlists: 'Open shortlists',
  err: 'Hand-offs did not load',
};

export const vi: typeof en = {
  title: 'Bàn giao',
  sent: (n: number) => `${n} đã gửi`,
  held: (n: number) => `${n} tạm giữ`,
  failed: (n: number) => `${n} lỗi`,
  queued: (n: number) => `${n} chờ gửi`,
  locked: (sys: string) => `${sys} đang khóa`,
  lockTip: 'Bàn giao mới phải chờ',
  colPerson: 'Ứng viên',
  colJob: 'Vị trí',
  colStatus: 'Trạng thái',
  colPosition: 'Vị trí định biên',
  colReceipt: 'Mã nhận',
  colUpdated: 'Cập nhật',
  state: { sent: 'Đã gửi', queued: 'Chờ gửi', held: 'Tạm giữ', failed: 'Lỗi' },
  posTip: (src: string) => `Vị trí trong ${src}`,
  refTip: (sys: string) => `Mã từ ${sys}`,
  tries: (n: number) => `${n} lần thử`,
  retry: 'Thử lại',
  tSent: 'Đã gửi',
  tHeld: 'Vẫn tạm giữ',
  tFailed: 'Thử lại lỗi',
  empty: 'Chưa có bàn giao',
  openShortlists: 'Mở danh sách',
  err: 'Không tải được bàn giao',
};

export const HANDOFF = byLang(en, vi);
