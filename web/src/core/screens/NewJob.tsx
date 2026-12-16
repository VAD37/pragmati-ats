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
import { ImportDrawer } from './newjob/ImportDrawer';
import type { SourceItemFull, SourceList } from '../types.jobs';
import { NO_ERRORS, formFromDraft, formFromJob, placeErrors, toBody, type Errors, type Form } from './newjob/model';
import '../styles/jobs.css';

export function NewJob() {
  const { cfg, term, toast, session, podFilter } = useApp();
  const nav = useNavigate();
  const w = jobWords(cfg.tenant_mode, term);
  const [step, setStep] = useState(0);
  const [mode, setMode] = useState<StartMode>('text');
  const [text, setText] = useState('');
  const [copyId, setCopyId] = useState('');
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [form, setForm] = useState<Form | null>(null);
  const fixedPod = session.pilot ? session.pods?.find((p) => p.id === session.pod) : undefined;
  const pilotPods = session.pilot ? session.pods : undefined;
  const chosenPod = fixedPod ?? pilotPods?.find((p) => p.name === form?.unit);
  const podRequired = !!pilotPods?.length && !chosenPod;
  const [drafting, setDrafting] = useState(false);
  const [draftFailed, setDraftFailed] = useState(false);
  const [sampleBusy, setSampleBusy] = useState(false);
  const [creating, setCreating] = useState<'rank' | 'only' | null>(null);
  const [errors, setErrors] = useState<Errors>(NO_ERRORS);
  const [pool, setPool] = useState<number | null>(null);
  const sourceName = cfg.job_source?.name ?? null;
  const [importOpen, setImportOpen] = useState(false);
  const [source, setSource] = useState<SourceList | null>(null);
  const [sourceFailed, setSourceFailed] = useState(false);
  const [picking, setPicking] = useState<string | null>(null);
  const [picked, setPicked] = useState<SourceItemFull | null>(null);
  const loadSource = () => { setSourceFailed(false); setSource(null); jobsApi.source().then(setSource).catch(() => setSourceFailed(true)); };
  const openImport = () => { setImportOpen(true); loadSource(); };

  useEffect(() => {
    let live = true;
    api.jobs().then((j) => { if (live) { setJobs(j); setCopyId((c) => c || j[0]?.id || ''); } }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  const units = useMemo(() => [...new Set(jobs.map((j) => j.unit).filter(Boolean))], [jobs]);

  const useSample = () => {
    setSampleBusy(true);
    jobsApi.sampleJd().then((s) => { setText(s.text); setPicked(null); setDraftFailed(false); }).catch(() => toast(S.njSampleFailed, 'err')).finally(() => setSampleBusy(false));
  };
  const draft = async (item: SourceItemFull | null = picked) => {
    setDrafting(true); setDraftFailed(false);
    try {
      let next: Form | null = null;
      const fromDraft = async (t: string, jd: string) => { const d = await jobsApi.draft(t); setPool(d.pool_size ?? null); return formFromDraft(d, jd); };
      if (item) next = { ...(await fromDraft(item.text, item.text)), title: item.title, unit: item.unit, sourceRef: item.ref, budget: item.budget ?? null };
      else if (mode === 'text') next = await fromDraft(text, text);
      else {
        const job = await jobsApi.job(copyId);
        next = formFromJob(job) ?? { ...(await fromDraft(job.title, '')), source: 'similar', copiedTitle: job.title };
      }
      setForm(fixedPod ? { ...next, unit: fixedPod.name } : next); setErrors(NO_ERRORS); setStep(1);
    } catch { setDraftFailed(true); } finally { setDrafting(false); }
  };
  /** A row of the import drawer: its text fills step 1, then the draft goes on to criteria with the source's facts. */
  const pick = async (ref: string) => {
    setPicking(ref);
    try {
      const item = await jobsApi.sourceItem(ref);
      setMode('text'); setText(item.text); setPicked(item); setImportOpen(false);
      await draft(item);
    } catch { toast(S.njImportFailed, 'err'); } finally { setPicking(null); }
  };
  const create = async (rank: boolean) => {
    if (!form || podRequired) return;
    const { body, mustKeys, niceKeys } = toBody(form);
    setCreating(rank ? 'rank' : 'only');
    try {
      const job = await jobsApi.create(body, session.pilot ? session.pod ?? chosenPod?.id : podFilter);
      if (!session.pilot) guideDone('newjob');
      if (!rank) { nav(jobPath(job.id)); return; }
      const run = await jobsApi.scorePool(job.id).catch(() => null); // the job exists: land on it either way
      if (!run) toast(S.homeRankFailed, 'err');
      nav(jobPath(job.id, run?.run_id));
    } catch (e) {
      const no = refusal(e);
      if ((e as { status?: number }).status === 409 && form.sourceRef) {
        const id = (() => { try { const d = JSON.parse(String((e as Error).message)) as { job_id?: string }; return d.job_id; } catch { return undefined; } })();
        toast(S.njImported, 'ok');
        if (id) { nav(jobPath(id)); return; }
      }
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
        ? <StepText w={w} mode={mode} onMode={(m) => { setMode(m); setDraftFailed(false); }} text={text} onText={(t) => { setText(t); setDraftFailed(false); if (picked && t !== picked.text) setPicked(null); }} copyId={copyId} onCopyId={setCopyId}
            jobs={jobs} busy={drafting} failed={draftFailed} sampleBusy={sampleBusy} onSample={session.pilot ? undefined : useSample} onDraft={() => void draft()}
            sourceName={sourceName} onImport={openImport} />
        : <StepCriteria form={form} onForm={(f) => { setForm(f); if (errors.title || errors.years || errors.mustHead || errors.form) setErrors((e) => ({ must: e.must, nice: e.nice })); }}
            unitLabel={term('unit', 'Unit')} budgetLabel={cfg.ui.terminology.position_budget ? term('position_budget', S.njBudget) : null} units={units}
            fixedUnit={fixedPod?.name} podChoices={pilotPods?.map((p) => p.name)} podRequired={podRequired}
            errors={errors} onClearError={clearError} busy={creating} pool={pool} onBack={() => setStep(0)} onCreate={(rank) => void create(rank)} />}
      {importOpen && sourceName && <ImportDrawer name={sourceName} list={source} failed={sourceFailed} busyRef={picking} onPick={(r) => void pick(r)} onRetry={loadSource} onClose={() => setImportOpen(false)} />}
    </div>
  );
}
