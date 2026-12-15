// Copy for the inspector screen group. One owner per file. en and vi carry the same keys; ../strings.ts merges them into S.
export const en = {
  inspector: 'FDE Inspector',
  tabEvents: 'Events',
  tabControls: 'Controls',
  killSwitch: 'Turn AI off',
  aiOn: 'Turn AI on',
  injectTimeout: 'Inject AI timeout',
  injectLow: 'Inject low confidence',
  injectLimit: 'Inject provider limit',
  clearFault: 'Clear fault',
  fdeOnly: 'Only the FDE role injects faults.',
  turnOffTitle: 'Turn AI scoring off?',
  turnOffBody: 'This deployment scores new CVs by keyword rules. Others keep AI.',
  noEvents: 'No events yet. Upload or re-sort to see them.',
  showRaw: 'Show raw',
  hideRaw: 'Hide raw',
};
/** Vietnamese: same keys as en (type-checked). Starts as a copy; the owner of this file translates it. Full diacritics, sentence case, DS literals stay English. */
export const vi: typeof en = { ...en };


export const FAULT_WORD: Record<string, string> = { ai_timeout: 'AI timeout', low_confidence: 'low confidence', provider_limit: 'provider limit' };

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
