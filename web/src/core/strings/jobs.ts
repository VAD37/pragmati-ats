// Copy for the jobs screen group. One owner per file. en and vi carry the same keys; ../strings.ts merges them into S.
export const en = {
  jobsErr: 'Jobs did not load',
  noJobs: 'No open jobs',
  newJob: 'New job',
  cvCount: (n: number) => `${n} ${n === 1 ? 'CV' : 'CVs'}`,
};
/** Vietnamese: same keys as en (type-checked). Starts as a copy; the owner of this file translates it. Full diacritics, sentence case, DS literals stay English. */
export const vi: typeof en = { ...en };

