// All user-facing labels. Each screen group owns one file under ./strings/ (shell, guide, list, evidence, guest,
// inspector, jobs) that exports `en` and `vi` with the same keys. This file merges them into `S`, which always
// answers in the current language (EN | VI toggle), so `import { S } from '../strings'` keeps working.
// Words that differ per tenant come from cfg.ui.terminology via useApp().term(); Vietnamese ones from ./strings/terms.
import * as shell from './strings/shell';
import * as list from './strings/list';
import * as evidence from './strings/evidence';
import * as guest from './strings/guest';
import * as inspector from './strings/inspector';
import * as jobs from './strings/jobs';
import * as imports from './strings/imports';
import { byLang } from './strings/lang';

const EN = { ...shell.en, ...list.en, ...evidence.en, ...guest.en, ...inspector.en, ...jobs.en, ...imports.en };
const VI: typeof EN = { ...shell.vi, ...list.vi, ...evidence.vi, ...guest.vi, ...inspector.vi, ...jobs.vi, ...imports.vi };
export const S = byLang(EN, VI);

export { BAND_TEXT, FALLBACK_WORD, FALLBACK_LINE, ROLE_LABEL, roleLabel, DEG, DS } from './strings/shell';
export { INTEG, SECOND } from './strings/list';
export { FAULT_WORD, INSPECTOR } from './strings/inspector';
export { GUIDE, guideSteps, type GuideStep, type GuideKey } from './strings/guide';
export { getLang, setLang, useLang, type Lang } from './strings/lang';
