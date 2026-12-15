// Copy for the shell screen group. One owner per file. en and vi carry the same keys; ../strings.ts merges them into S.
export const en = {
  back: 'Back',
  done: 'Done',
  cancel: 'Cancel',
  close: 'Close',
  retry: 'Retry',
  loading: 'Loading',
  sharedCore: 'Shared core',
  kill: 'AI Scoring Paused',
  killRest: 'Deterministic Keyword Triage Active',
  turnAiOn: 'Turn AI on',
  // shell v2 (contract C1, I3, I4)
  navJobs: 'Jobs',
  navLinks: 'Shortlists',
  navPool: 'Unified Talent Pool',
  navSync: 'ERP Webhooks',
  navInspector: 'Inspector',
  railGroup: 'TalentFlow',
  comingSoon: 'Coming soon',
  viewingAs: 'Viewing as',
  roleRecruiter: 'Recruiter',
  roleFde: 'FDE · engineer view',
  roleFdeShort: 'FDE',
  pod: 'Pod',
  allPods: 'All pods',
  language: 'Language',
  crumbRoot: 'TalentFlow ATS',
  benchErp: 'Bench ERP',
  demoData: 'demo data',
  quota: (spent: string, cap: string, pct: number) => `AI Quota: ${spent} / ${cap} (${pct}%)`,
  collapseRail: 'Collapse menu',
  expandRail: 'Expand menu',
  appErr: 'Workspace did not load',
  dismiss: 'Dismiss',
  more: 'More',
  newAnswers: (n: number) => `${n} new ${n === 1 ? 'answer' : 'answers'}`,
};
/** Vietnamese: same keys as en (type-checked). Full diacritics, sentence case, no uppercase words. */
export const vi: typeof en = {
  back: 'Quay lại',
  done: 'Xong',
  cancel: 'Hủy',
  close: 'Đóng',
  retry: 'Thử lại',
  loading: 'Đang tải',
  sharedCore: 'Lõi dùng chung',
  kill: 'AI Scoring Paused',
  killRest: 'Deterministic Keyword Triage Active',
  turnAiOn: 'Bật AI',
  navJobs: 'Việc làm',
  navLinks: 'Danh sách rút gọn',
  navPool: 'Nguồn ứng viên chung',
  navSync: 'Webhook ERP',
  navInspector: 'Giám sát',
  railGroup: 'TalentFlow',
  comingSoon: 'Sắp ra mắt',
  viewingAs: 'Đang xem với vai trò',
  roleRecruiter: 'Chuyên viên tuyển dụng',
  roleFde: 'FDE · góc nhìn kỹ sư',
  roleFdeShort: 'FDE',
  pod: 'Nhóm',
  allPods: 'Tất cả nhóm',
  language: 'Ngôn ngữ',
  crumbRoot: 'TalentFlow ATS',
  benchErp: 'Bench ERP',
  demoData: 'dữ liệu mẫu',
  quota: (spent: string, cap: string, pct: number) => `AI Quota: ${spent} / ${cap} (${pct}%)`,
  collapseRail: 'Thu gọn menu',
  expandRail: 'Mở rộng menu',
  appErr: 'Không tải được không gian làm việc',
  dismiss: 'Bỏ qua',
  more: 'Thêm',
  newAnswers: (n: number) => `${n} câu trả lời mới`,
};

/** DS literal strings: English in both languages, each shown once with data-ds. */
export const DS = {
  securityLiteral: 'Vietnam Sovereign VPC · RLS Active',
  securityChip: 'Demo host · RLS Active',
  isolation: 'Pod Isolation Active',
  isolatedRls: 'Isolated RLS',
  quotaWarn: (pct: number) => `AI Quota: ${pct}% Used — Tier-1 Pre-Filter Active`,
  erpPill: 'Bench ERP Synced · 142ms · v2.1 Schema',
  erpPillShort: 'Bench ERP · 142ms',
  erpLocked: 'ERP Maintenance Lock — 3 Events Queued (Auto-Retry 01:31 ICT)',
  erpLockedShort: 'ERP Maintenance Lock',
  payrollLock: 'VN-PaySync 48h Payroll Lock Active',
  payrollLockLink: 'Risk-Committee ID logged',
  extractionFailed: 'Extraction Failed — Open Raw PDF',
  piiRedacted: 'PII Redacted Pre-Inference',
  rlsVerified: 'RLS Context Verified',
  cachedFree: 'Cached ($0.00)',
  cachedInstant: 'Instant Cached',
  modules: ['PeopleCore', 'VN-PaySync', 'TimeGrid', 'PerfCycle 360'],
} as const;


export const BAND_TEXT: Record<'A' | 'B' | 'C' | 'D', string> = {
  A: 'Strong Criteria Match',
  B: 'Partial Match — Verify Gaps',
  C: 'Low Alignment — Hold',
  D: 'Manual Review Required',
};

export const FALLBACK_WORD: Record<string, string> = {
  ai_off: 'AI paused', ai_quota: 'AI paused', budget: 'AI paused', ai_timeout: 'AI timeout', ai_error: 'AI timeout', low_confidence: 'AI unsure', refusal: 'AI declined', no_text: 'No text',
};

export const FALLBACK_LINE: Record<string, string> = {
  ai_off: 'AI is paused', budget: 'AI is paused', ai_timeout: 'the AI timed out', ai_error: 'the AI returned an error', ai_quota: 'AI is paused', low_confidence: 'the AI was unsure', refusal: 'the AI declined to assess this CV', no_text: 'there was no readable text',
};

export const ROLE_LABEL: Record<string, string> = {
  recruiter: 'Recruiter', fde: 'FDE', admin: 'Admin',
};

export const roleLabel = (r: string) => ROLE_LABEL[r] ?? r.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

/** Degraded mode (docs/ux/degraded.md). Tenant words (support name, guest disclosure) come from terminology, never from here. */
export const DEG = {
  killLine: 'AI Scoring Paused — Deterministic Keyword Triage Active',
  budgetLine: 'AI budget reached — Keyword Triage Active',
  backLine: (k: number) => `AI scoring is back · ${k} keyword-only`,
  progress: (done: number, k: number) => `${done} / ${k} re-scored`,
  chip: 'Keyword Match',
  rescore: 'Re-score with AI',
  rescored: (n: number) => `${n} CVs re-scored`,
  perCv: 0.00052,
} as const;
