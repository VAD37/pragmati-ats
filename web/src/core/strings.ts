// All user-facing labels live here (UX contract: docs/ux/screens.md). Words that differ per tenant come from
// cfg.ui.terminology via useApp().term(); the defaults below are neutral and never name a client.
export const S = {
  // actions
  chooseFiles: 'Choose files',
  demoBatch: 'Load demo batch',
  send: 'Send shortlist',
  sendCount: (label: string, n: number) => `${label} (${n})`,
  tickToSend: 'Tick people to send',
  bandA: (n: number) => `Band A ticked by default (${n}). Change the ticks before sending.`,
  dropHint: 'Drop CVs here · PDF, DOCX, TXT · masked before any AI call',
  closeEvidence: 'Close',
  saveBand: 'Save band change',
  changeBand: 'Change band',
  whyPlaceholder: 'Why (at least 20 characters)',
  addToShortlist: 'Add to shortlist',
  onShortlist: 'On shortlist',
  remove: 'Remove',
  showList: 'Show ranked list',
  sendAnswer: 'Send answer',
  back: 'Back',
  createLink: 'Create review link',
  copyLink: 'Copy link',
  revokeLink: 'Revoke link',
  done: 'Done',
  cancel: 'Cancel',
  close: 'Close',
  retry: 'Retry',
  clearFilters: 'Clear filters',
  resetWeights: 'Reset weights',
  searchPh: 'Search by name',
  // cost modal (DS 5.2)
  costTitle: (n: number) => `Score ${n} new CV${n === 1 ? '' : 's'} with AI?`,
  confirmSpend: (n: number) => `Score ${n} CV${n === 1 ? '' : 's'}`,
  costBody: (fresh: number) => `${fresh} new CV${fresh === 1 ? '' : 's'}. Re-sorting afterwards costs $0.00.`,
  costFresh: 'Fresh CVs',
  costCached: 'Cached CVs',
  costProjected: 'Projected batch cost',
  costCeiling: 'Batch ceiling',
  costQuota: 'AI quota left this month',
  // shell
  inspector: 'FDE Inspector',
  loading: 'Loading',
  sharedCore: 'Shared core',
  notDemo: 'Not part of this demo',
  kill: 'AI Scoring Paused',
  killRest: 'Deterministic Keyword Triage Active',
  turnAiOn: 'Turn AI on',
  budget: 'AI budget reached',
  budgetRest: 'New CVs use keyword rules · Cached results still work',
  vpc: 'Vietnam Sovereign VPC · RLS Active',
  isolation: 'Pod Isolation Active',
  roleLabel: 'Role',
  // inspector
  tabEvents: 'Events',
  tabControls: 'Controls',
  killSwitch: 'Turn AI off',
  aiOn: 'Turn AI on',
  injectTimeout: 'Inject AI timeout',
  injectLow: 'Inject low confidence',
  clearFault: 'Clear fault',
  fdeOnly: 'Only the FDE role injects faults.',
  turnOffTitle: 'Turn AI scoring off?',
  turnOffBody: 'This deployment scores new CVs by keyword rules. Others keep AI.',
  noEvents: 'No events yet. Upload or re-sort to see them.',
  showRaw: 'Show raw',
  hideRaw: 'Hide raw',
  // lists
  noCvs: 'No CVs on this job yet.',
  noMatch: 'Nobody matches these filters.',
  // errors
  rankedErr: 'The ranked list did not load.',
  evidenceErr: 'Evidence did not load.',
  nothingLost: 'Nothing was lost.',
  uploadErr: 'Upload did not finish. Nothing was lost. Retry',
  // evidence
  maskedBefore: 'Personal details hidden before the AI read it',
  piiRedacted: 'Personal details hidden before the AI read it',
  noQuote: 'No quote in the CV for this part, so it scored 0.',
  manualBody: 'No readable text. Needs OCR or a person to read the file. This is not a score of 0.',
  injectedBanner: (span: string) => `Instruction hidden in the CV (${span}) was ignored. Scored on the CV text only.`,
  nothingMasked: 'Nothing personal found to mask.',
  // guest
  guestLoading: 'Loading the shortlist',
  guestGone: 'This link has expired or was revoked. Ask the person who sent it for a new one.',
  guestUnavailable: 'Link unavailable',
  guestNotSaved: 'Your answer was not saved. Nothing was lost. Send again.',
  guestScope: 'Answering as guest · this shortlist only',
  guestAllDone: 'All answered. The recruiter sees your answers.',
  guestEmpty: 'Nobody is on this shortlist now.',
  residual: 'Residual PII Scan',
  privacyPass: 'Privacy check passed: no names, phone numbers or emails in this page',
  privacyFail: 'Privacy check failed: do not share this page',
  hiddenBeforeAi: 'Personal details hidden before the AI read it',
  guestAllDoneTo: (n: number, to: string) => `All ${n} answered. Your answers were sent to ${to || 'the recruiter'}.`,
  removedServer: 'Removed on the server',
} as const;

export const BAND_TEXT: Record<'A' | 'B' | 'C' | 'D', string> = {
  A: 'Strong Criteria Match',
  B: 'Partial Match — Verify Gaps',
  C: 'Low Alignment — Hold',
  D: 'Manual Review Required',
};

export const FALLBACK_WORD: Record<string, string> = {
  ai_off: 'AI off', ai_timeout: 'AI timeout', ai_error: 'AI error', ai_quota: 'AI limit', low_confidence: 'AI unsure', no_text: 'No text',
};
export const FALLBACK_LINE: Record<string, string> = {
  ai_off: 'AI is off', ai_timeout: 'the AI timed out', ai_error: 'the AI returned an error', ai_quota: 'AI provider limit reached — scored by keyword rules', low_confidence: 'the AI was unsure', no_text: 'there was no readable text',
};

export const ROLE_LABEL: Record<string, string> = {
  recruiter: 'Recruiter', fde: 'FDE', admin: 'Admin',
};
export const roleLabel = (r: string) => ROLE_LABEL[r] ?? r.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

export const FAULT_WORD: Record<string, string> = { ai_timeout: 'AI timeout', low_confidence: 'low confidence' };

export const INSPECTOR = {
  quota: 'AI provider limit reached — keyword rules active',
  statusReal: 'AI on · real calls',
  statusMock: 'AI on · mock replies',
  statusOff: (since: string) => `AI off${since ? ` since ${since} ICT` : ''} · keyword rules`,
  only: (product: string) => `${product} only`,
  tts: 'Time to shortlist',
  noData: 'no data yet',
  saved: 'Saved this batch',
  thisRun: 'This run',
  perCold: 'Cost per CV, cold',
  perEval: 'Blended cost per eval',
  perRun: 'Cost per run',
  budget: 'Budget',
  gateEval: 'target ≤ $0.08',
  gateRun: 'Deal Desk gate ≤ $0.12 · was $4.12',
  assumption: 'Assumption',
  filters: ['All', 'Guards', 'Cost', 'Guest'] as const,
  aiScoring: 'AI scoring',
  on: 'On',
  offRules: 'Off: keyword rules only',
  faults: 'Faults',
  faultOn: (f: string) => `Fault on: ${f} · next new CVs fall back`,
  reasonLogged: 'Reason (logged)',
  reset: 'Reset demo data',
  eventsErr: 'Events did not load. Retrying.',
} as const;
