// New job, step 1 (contract C3, H7, H11, H12, K8): what is the job. Two start cards, the text, one primary.
import { useId } from 'react';
import { Link } from 'react-router-dom';
import type { JobSummary } from '../../types';
import { S } from '../../strings';
import type { JobWords } from '../../strings/jobs';
import { Button, Card, Icon, Tag } from '../../components/ui';

export const MIN_CHARS = 40;
export type StartMode = 'text' | 'copy';

export function StepText({ w, mode, onMode, text, onText, copyId, onCopyId, jobs, busy, failed, sampleBusy, onSample, onDraft, sourceName, onImport }: {
  /** The tenant's job source (`Import from {name}`); null hides the button. */
  sourceName?: string | null; onImport?: () => void;
  w: JobWords; mode: StartMode; onMode: (m: StartMode) => void; text: string; onText: (t: string) => void; copyId: string; onCopyId: (id: string) => void;
  jobs: JobSummary[]; busy: boolean; failed: boolean; sampleBusy: boolean; onSample: () => void; onDraft: () => void;
}) {
  const name = useId();
  const short = mode === 'text' && text.trim().length < MIN_CHARS;
  const off = mode === 'text' ? short : !copyId;
  const choice = (m: StartMode, icon: 'file' | 'copy', label: string, optional = false) => (
    <label className="nj-choice">
      <input type="radio" className="sr" name={name} checked={mode === m} onChange={() => onMode(m)} />
      <Icon name={icon} /><span>{label}</span>{optional && <span className="nj-optional">{S.njOptional}</span>}<span className="nj-dot" aria-hidden="true">{mode === m && <Icon name="check" size={12} />}</span>
    </label>
  );
  return (
    <>
      <Card>
        <fieldset className="nj-start">
          <legend className="field-label">{S.njStartFrom}</legend>
          {choice('text', 'file', S.njPasted)}
          {choice('copy', 'copy', S.njExisting(w.job), true)}
        </fieldset>
        {mode === 'text' ? (
          <div className="field">
            <div className="nj-label-row">
              <label className="field-label" htmlFor={`${name}-text`}>{S.njStepText(w.Job)}</label>
              <span className="nj-label-acts">
                {sourceName && onImport && <Button icon="briefcase" data-testid="import-source-open" onClick={onImport}>{S.njImportFrom(sourceName)}</Button>}
                <Button icon="download" data-testid="use-sample" busy={sampleBusy} onClick={onSample}>{S.njUseSample}</Button>
              </span>
            </div>
            <textarea id={`${name}-text`} className="textarea nj-text" value={text} onChange={(e) => onText(e.target.value)} spellCheck={false} />
          </div>
        ) : (
          <label className="field">
            <span className="field-label">{S.njCopyFrom}</span>
            <select className="select" value={copyId} onChange={(e) => onCopyId(e.target.value)}>
              {jobs.map((j) => <option key={j.id} value={j.id}>{j.title}</option>)}
            </select>
          </label>
        )}
      </Card>
      <div className="nj-foot">
        <Link to="/" className="btn btn-ghost">{S.cancel}</Link>
        <span className="grow" />
        {failed && !busy && <span className="nj-alert" role="alert">{S.njDraftFailed}</span>}
        {short && <Tag>{S.njMinChars}</Tag>}
        <Button variant="primary" data-primary icon={failed ? 'refresh' : 'chevron-right'} busy={busy} disabled={off} onClick={onDraft}>
          {busy ? S.njDrafting : failed ? S.retry : mode === 'text' ? S.njDraft : S.njCopy}
        </Button>
      </div>
    </>
  );
}
