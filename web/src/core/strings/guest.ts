// Copy for the guest screen group. One owner per file. en and vi carry the same keys; ../strings.ts merges them into S.
export const en = {
  sendAnswer: 'Send answer',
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
  hiddenBeforeSharing: 'Personal details hidden before sharing',
  hiddenBeforeAi: 'Personal details hidden before the AI read it',
  guestAllDoneTo: (n: number, to: string) => `All ${n} answered. Your answers were sent to ${to || 'the recruiter'}.`,
};
/** Vietnamese: same keys as en (type-checked). Starts as a copy; the owner of this file translates it. Full diacritics, sentence case, DS literals stay English. */
export const vi: typeof en = { ...en };

