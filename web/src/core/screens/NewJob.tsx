// New job (contract C3 as amended by H7, H11, H12 and K8): two steps. 1 {Job} text, 2 Criteria. Create and rank lands on the job page.
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { jobPath, jobsApi, refusal } from '../api.jobs';
import { useApp } from '../state';
import type { JobSummary } from '../types';
import { S } from '../strings';
import { jobWords } from '../strings/jobs';
import { guideDone } from '../components/Guide';
import { PageHead, Stepper } from '../components/ui';
import { StepText, type StartMode } from './newjob/StepText';
import { StepCriteria } from './newjob/StepCriteria';
import { NO_ERRORS, formFromDraft, formFromJob, placeErrors, toBody, type Errors, type Form } from './newjob/model';
import '../styles/jobs.css';

export function NewJob() {
  const { cfg, term, toast } = useApp();
  const nav = useNavigate();
  const w = jobWords(cfg.tenant_mode, term);
  const [step, setStep] = useState(0);
  const [mode, setMode] = useState<StartMode>('text');
  const [text, setText] = useState('');
  const [copyId, setCopyId] = useState('');
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [form, setForm] = useState<Form | null>(null);
  const [drafting, setDrafting] = useState(false);
  const [draftFailed, setDraftFailed] = useState(false);
  const [sampleBusy, setSampleBusy] = useState(false);
  const [creating, setCreating] = useState<'rank' | 'only' | null>(null);
  const [errors, setErrors] = useState<Errors>(NO_ERRORS);
  const [pool, setPool] = useState<number | null>(null);

  useEffect(() => {
    let live = true;
    api.jobs().then((j) => { if (live) { setJobs(j); setCopyId((c) => c || j[0]?.id || ''); } }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  const units = useMemo(() => [...new Set(jobs.map((j) => j.unit).filter(Boolean))], [jobs]);

  const useSample = () => {
    setSampleBusy(true);
    jobsApi.sampleJd().then((s) => { setText(s.text); setDraftFailed(false); }).catch(() => toast(S.njSampleFailed, 'err')).finally(() => setSampleBusy(false));
  };
  const draft = async () => {
    setDrafting(true); setDraftFailed(false);
    try {
      let next: Form | null = null;
      const fromDraft = async (t: string, jd: string) => { const d = await jobsApi.draft(t); setPool(d.pool_size ?? null); return formFromDraft(d, jd); };
      if (mode === 'text') next = await fromDraft(text, text);
      else {
        const job = await jobsApi.job(copyId);
        next = formFromJob(job) ?? { ...(await fromDraft(job.title, '')), source: 'similar', copiedTitle: job.title };
      }
      setForm(next); setErrors(NO_ERRORS); setStep(1);
    } catch { setDraftFailed(true); } finally { setDrafting(false); }
  };
  const create = async (rank: boolean) => {
    if (!form) return;
    const { body, mustKeys, niceKeys } = toBody(form);
    setCreating(rank ? 'rank' : 'only');
    try {
      const job = await jobsApi.create(body);
      guideDone('newjob');
      if (!rank) { nav(jobPath(job.id)); return; }
      const run = await jobsApi.scorePool(job.id).catch(() => null); // the job exists: land on it either way
      if (!run) toast(S.homeRankFailed, 'err');
      nav(jobPath(job.id, run?.run_id));
    } catch (e) {
      const no = refusal(e);
      if (no) setErrors(no.reasons.length ? placeErrors(no.reasons, mustKeys, niceKeys) : { ...NO_ERRORS, form: no.detail });
      else toast(S.njCreateFailed, 'err');
      setCreating(null);
    }
  };
  const clearError = (list: 'must' | 'nice', key: number) => setErrors((e) => { const next = { ...e[list] }; delete next[key]; return { ...e, [list]: next }; });

  return (
    <div className={`page page-narrow nj ${step === 1 && form ? 'nj-wide' : ''}`}>
      <PageHead title={w.newJob} crumb={[{ label: term('job_plural', S.navJobs), to: '/' }]} />
      <div><Stepper steps={[S.njStepText(w.Job), S.njStepCriteria]} current={step} /></div>
      {step === 0 || !form
        ? <StepText w={w} mode={mode} onMode={(m) => { setMode(m); setDraftFailed(false); }} text={text} onText={(t) => { setText(t); setDraftFailed(false); }} copyId={copyId} onCopyId={setCopyId}
            jobs={jobs} busy={drafting} failed={draftFailed} sampleBusy={sampleBusy} onSample={useSample} onDraft={() => void draft()} />
        : <StepCriteria form={form} onForm={(f) => { setForm(f); if (errors.title || errors.years || errors.mustHead || errors.form) setErrors((e) => ({ must: e.must, nice: e.nice })); }}
            unitLabel={term('unit', 'Unit')} budgetLabel={cfg.ui.terminology.position_budget ? term('position_budget', S.njBudget) : null} units={units} errors={errors} onClearError={clearError} busy={creating} pool={pool} onBack={() => setStep(0)} onCreate={(rank) => void create(rank)} />}
    </div>
  );
}
