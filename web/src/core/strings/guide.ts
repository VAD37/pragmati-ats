// Copy and step data for the demo guide (contract H8). One owner per file. Titles only, no sentences.
import { byLang, getLang } from './lang';

export type GuideKey = 'open' | 'evidence' | 'send' | 'answer' | 'newjob' | 'inspector';
type Mode = 'with_hcm' | 'standalone';
export interface GuideStep {
  key: GuideKey;
  title: string;
  /** A path ({first} = the first job), 'guest' = the newest guest link in a new tab, 'inspector' = switch to FDE and open the Inspector. */
  target: string;
}
const TARGET: Record<GuideKey, string> = { open: '/jobs/{first}', evidence: '/jobs/{first}?cv=top', send: '/jobs/{first}?send=1', answer: 'guest', newjob: '/jobs/new', inspector: 'inspector' };
const ORDER: GuideKey[] = ['open', 'evidence', 'send', 'answer', 'newjob', 'inspector'];

export const en = {
  open: 'Guide',
  title: (n: number) => `Guide · ${n} steps`,
  dismiss: 'Close guide',
  afterSend: 'After step 3',
  pill: (done: number, n: number) => `Guide · ${done} of ${n}`,
  other: (name: string) => `Open ${name}`,
};
export const vi: typeof en = {
  open: 'Hướng dẫn',
  title: (n: number) => `Hướng dẫn · ${n} bước`,
  dismiss: 'Đóng hướng dẫn',
  afterSend: 'Sau bước 3',
  pill: (done: number, n: number) => `Hướng dẫn · ${done}/${n}`,
  other: (name: string) => `Mở ${name}`,
};
export const GUIDE = byLang(en, vi);

const STEPS_EN: Record<Mode, Record<GuideKey, string>> = {
  with_hcm: { open: 'Open a job', evidence: "Read one candidate's evidence", send: 'Send to Risk', answer: 'Answer as Risk', newjob: 'Create a job from text', inspector: 'See guardrails and cost' },
  standalone: { open: 'Open a demand', evidence: "Read one engineer's evidence", send: 'Send blind shortlist', answer: 'Answer as the client', newjob: 'Create a demand from text', inspector: 'See guardrails and cost' },
};
const STEPS_VI: typeof STEPS_EN = {
  with_hcm: { open: 'Mở một việc làm', evidence: 'Đọc bằng chứng của một ứng viên', send: 'Gửi Hội đồng rủi ro', answer: 'Trả lời thay Hội đồng rủi ro', newjob: 'Tạo việc làm từ văn bản', inspector: 'Xem rào chắn và chi phí' },
  standalone: { open: 'Mở một nhu cầu', evidence: 'Đọc bằng chứng của một kỹ sư', send: 'Gửi danh sách ẩn danh', answer: 'Trả lời thay khách hàng', newjob: 'Tạo nhu cầu từ văn bản', inspector: 'Xem rào chắn và chi phí' },
};
export function guideSteps(mode: Mode): GuideStep[] {
  const t = (getLang() === 'vi' ? STEPS_VI : STEPS_EN)[mode] ?? STEPS_EN.with_hcm;
  return ORDER.map((key) => ({ key, title: t[key], target: TARGET[key] }));
}
