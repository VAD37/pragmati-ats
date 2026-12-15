// New job, step 2 (contract C3, H11, K8): are these the right criteria. Compact editable lines, chips, one primary.
import { useId, useState } from 'react';
import { S } from '../../strings';
import { Button, Card, Icon, Tag } from '../../components/ui';
import { errorCount, newLine, seedKeywords, type Errors, type Form, type Line } from './model';

/** Chips with an inline add box: Enter or comma adds, x removes. */
function Chips({ items, onChange, placeholder, label }: { items: string[]; onChange: (xs: string[]) => void; placeholder: string; label: string }) {
  const [draft, setDraft] = useState('');
  const add = () => { const v = draft.trim().replace(/,$/, ''); if (v && !items.includes(v)) onChange([...items, v]); setDraft(''); };
  return (
    <div className="nj-chips">
      {items.map((it, i) => (
        <span key={`${it}-${i}`} className="nj-chip"><span data-quote>{it}</span>
          <button type="button" title={S.njRemove} aria-label={`${S.njRemove}: ${it}`} onClick={() => onChange(items.filter((_, j) => j !== i))}><Icon name="x" size={12} /></button>
        </span>
      ))}
      <input className="nj-chip-input" value={draft} placeholder={placeholder} aria-label={label} onChange={(e) => setDraft(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(); } }} />
    </div>
  );
}

/** One criterion per line: number, text, keyword icon with its count, remove. The server's refusal sits under its line. */
function Lines({ title, lines, onChange, errors, head, testId }: { title: string; lines: Line[]; onChange: (xs: Line[]) => void; errors: Record<number, string>; head?: string; testId?: string }) {
  const [openKey, setOpenKey] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const set = (key: number, patch: Partial<Line>) => onChange(lines.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const add = () => { const v = draft.trim(); if (!v) return; onChange([...lines, newLine(v)]); setDraft(''); };
  return (
    <section className="card card-flush elist">
      <header className="card-head"><h2>{title}<span className="count num">{lines.length}</span></h2>{head && <span className="field-err" role="alert" data-quote>{head}</span>}</header>
      <ul className="elist-rows nj-lines" data-testid={testId}>
        {lines.map((l, i) => {
          const err = errors[l.key];
          return (
            <li key={l.key} className="elist-row nj-line" data-testid="row" aria-invalid={err ? true : undefined}>
              <span className="elist-n num">{i + 1}</span>
              <input className="elist-input" value={l.text} aria-label={`${title} ${i + 1}`} aria-invalid={err ? true : undefined}
                onChange={(e) => set(l.key, { text: e.target.value, ...(l.auto ? { keywords: seedKeywords(e.target.value) } : {}) })} />
              <button type="button" className="btn btn-icon btn-sm nj-kw-btn" title={S.njKeywords} aria-label={`${S.njKeywords} ${i + 1}`} aria-expanded={openKey === l.key} onClick={() => setOpenKey(openKey === l.key ? null : l.key)}>
                <Icon name="search" size={14} /><span className="num">{l.keywords.length}</span>
              </button>
              <button type="button" className="btn btn-icon btn-sm" title={S.njRemove} aria-label={`${S.njRemove} ${i + 1}`} onClick={() => onChange(lines.filter((x) => x.key !== l.key))}><Icon name="x" size={14} /></button>
              {openKey === l.key && <div className="nj-line-more"><Chips items={l.keywords} onChange={(k) => set(l.key, { keywords: k, auto: false })} placeholder={S.njAddKeyword} label={`${S.njAddKeyword} ${i + 1}`} /></div>}
              {err && <div className="field-err nj-line-err" role="alert" data-quote>{err}</div>}
            </li>
          );
        })}
      </ul>
      <div className="elist-row elist-add">
        <span className="elist-n"><Icon name="plus" size={14} /></span>
        <input className="elist-input" value={draft} placeholder={S.njAddLine} aria-label={`${S.njAddLine}: ${title}`} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } }} />
        <button type="button" className="btn btn-icon btn-sm" title={S.njAddLine} aria-label={S.njAddLine} disabled={!draft.trim()} onClick={add}><Icon name="plus" size={14} /></button>
      </div>
    </section>
  );
}

export function StepCriteria({ form, onForm, unitLabel, units, errors, onClearError, busy, onBack, onCreate }: {
  form: Form; onForm: (f: Form) => void; unitLabel: string; units: string[]; errors: Errors; onClearError: (list: 'must' | 'nice', key: number) => void;
  busy: 'rank' | 'only' | null; onBack: () => void; onCreate: (rank: boolean) => void;
}) {
  const id = useId();
  const nErr = errorCount(errors);
  const setLines = (list: 'must' | 'nice') => (xs: Line[]) => {
    const before = new Map(form[list].map((l) => [l.key, l.text]));
    xs.forEach((l) => { if (errors[list][l.key] && before.get(l.key) !== l.text) onClearError(list, l.key); });
    onForm({ ...form, [list]: xs });
  };
  const source = form.source === 'ai' ? <span className="ai-tag">{S.njSrcAi}</span>
    : form.source === 'similar' ? <Tag icon="copy">{form.copiedTitle ? S.njSrcCopied(form.copiedTitle) : S.njCopy}</Tag> : <Tag>{S.njSrcKeywords}</Tag>;
  return (
    <>
      <Card>
        <div className="nj-fields">
          <label className="field"><span className="nj-label-row"><span className="field-label">{S.njTitle}</span>{source}</span>
            <input className="input" value={form.title} aria-invalid={errors.title ? true : undefined} onChange={(e) => onForm({ ...form, title: e.target.value })} />
            {errors.title && <span className="field-err" role="alert" data-quote>{errors.title}</span>}
          </label>
          <label className="field"><span className="nj-label-row"><span className="field-label">{unitLabel}</span></span>
            <input className="input" list={`${id}-units`} value={form.unit} onChange={(e) => onForm({ ...form, unit: e.target.value })} />
            <datalist id={`${id}-units`}>{units.map((u) => <option key={u} value={u} />)}</datalist>
          </label>
          <label className="field"><span className="nj-label-row"><span className="field-label">{S.njYears}</span></span>
            <input className="input num" type="number" min={0} max={40} value={form.years} aria-invalid={errors.years ? true : undefined} onChange={(e) => onForm({ ...form, years: e.target.value })} />
          </label>
        </div>
        {errors.years && <span className="field-err" role="alert" data-quote>{errors.years}</span>}
      </Card>

      <Lines title={S.njMust} lines={form.must} onChange={setLines('must')} errors={errors.must} head={errors.mustHead} testId="list" />

      <div className="nj-two">
        <Card title={S.njSkills} count={form.skills.length}>
          <Chips items={form.skills} onChange={(skills) => onForm({ ...form, skills })} placeholder={S.njAddSkill} label={S.njAddSkill} />
        </Card>
        <Card title={S.njNice} count={form.nice.length}>
          <Chips items={form.nice.map((l) => l.text)} label={`${S.njAddLine}: ${S.njNice}`} placeholder={S.njAddLine}
            onChange={(xs) => setLines('nice')(xs.map((t) => form.nice.find((l) => l.text === t) ?? newLine(t)))} />
          {Object.entries(errors.nice).map(([k, text]) => <span key={k} className="field-err" role="alert" data-quote>{text}</span>)}
        </Card>
      </div>

      <div className="nj-foot">
        <Button icon="chevron-left" disabled={busy !== null} onClick={onBack}>{S.back}</Button>
        <span className="grow" />
        {errors.form && <span className="field-err" role="alert" data-quote>{errors.form}</span>}
        {nErr > 0 && <span className="nj-alert" role="status">{S.njFix(nErr)}</span>}
        <Button busy={busy === 'only'} disabled={busy !== null} onClick={() => onCreate(false)}>{S.njCreateOnly}</Button>
        <Button variant="primary" data-primary icon="list" busy={busy === 'rank'} disabled={busy !== null} onClick={() => onCreate(true)}>{S.njCreateRank}</Button>
      </div>
    </>
  );
}
