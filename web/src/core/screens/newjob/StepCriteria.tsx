// New job, step 2 (contract C3, H11, K8): are these the right criteria. Compact editable lines, chips, one primary.
import { useEffect, useId, useRef, useState } from 'react';
import { S } from '../../strings';
import { Button, Card, Flag, Icon, Tag } from '../../components/ui';
import { fmtVnd } from '../../util';
import { BUDGET_BANDS_VND, errorCount, newLine, reasonLine, seedKeywords, type Errors, type Form, type Line } from './model';

/** Chips with an inline add box: Enter or comma adds, x removes. */
function Chips({ items, onChange, placeholder, label }: { items: string[]; onChange: (xs: string[]) => void; placeholder: string; label: string }) {
  const [draft, setDraft] = useState('');
  const add = () => { const v = draft.trim().replace(/,$/, ''); if (v && !items.includes(v)) onChange([...items, v]); setDraft(''); };
  return (
    <div className="nj-chips">
      {items.map((it, i) => (
        <span key={`${it}-${i}`} className="nj-chip"><span data-quote title={it}>{it}</span>
          <button type="button" title={S.njRemove} aria-label={`${S.njRemove}: ${it}`} onClick={() => onChange(items.filter((_, j) => j !== i))}><Icon name="x" size={12} /></button>
        </span>
      ))}
      <input className="nj-chip-input" value={draft} placeholder={placeholder} aria-label={label} onChange={(e) => setDraft(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(); } }} />
    </div>
  );
}

/** The refusal of one line, as one short line; the server's full reason is its title. */
function LineError({ reason }: { reason: string }) {
  const r = reasonLine(reason);
  return <div className="field-err nj-line-err" role="alert" title={reason}>{r.what ? S.njNotJob(r.what) : r.empty ? S.njLineEmpty : <span data-quote>{r.text}</span>}</div>;
}

/** One criterion per line: number, text, remove. A line shows its keywords only while it is being edited; a line with none says so. */
function Lines({ title, lines, onChange, errors, head, testId }: { title: string; lines: Line[]; onChange: (xs: Line[]) => void; errors: Record<number, string>; head?: string; testId?: string }) {
  const [editKey, setEditKey] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const set = (key: number, patch: Partial<Line>) => onChange(lines.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  const add = () => { const v = draft.trim(); if (!v) return; onChange([...lines, newLine(v)]); setDraft(''); };
  // Rows hidden below the cut: the head then offers a scroll-down icon and the add row a stronger edge, so a long list reads as scrollable.
  const box = useRef<HTMLUListElement>(null);
  const [more, setMore] = useState(false);
  const measure = () => { const el = box.current; if (el) setMore(el.scrollHeight - el.scrollTop - el.clientHeight > 4); };
  useEffect(measure, [lines.length, editKey, errors]);
  useEffect(() => { window.addEventListener('resize', measure); return () => window.removeEventListener('resize', measure); }, []);
  return (
    <section className="card card-flush elist nj-must">
      <header className="card-head"><h2>{title}<span className="count num">{lines.length}</span></h2>{head && <span className="field-err" role="alert" title={head} data-quote>{reasonLine(head).text}</span>}
        {more && <button type="button" className="btn btn-icon btn-sm" title={S.more} aria-label={S.more} onClick={() => box.current?.scrollBy?.({ top: box.current.clientHeight - 34, behavior: 'smooth' })}><Icon name="chevron-down" size={14} /></button>}</header>
      <ul className="elist-rows nj-lines" data-testid={testId} tabIndex={-1} ref={box} onScroll={measure}>
        {lines.map((l, i) => {
          const err = errors[l.key];
          const editing = editKey === l.key;
          return (
            <li key={l.key} className="elist-row nj-line" data-testid="row" aria-invalid={err ? true : undefined}
              onFocus={() => setEditKey(l.key)} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setEditKey((k) => (k === l.key ? null : k)); }}>
              <span className="elist-n num">{i + 1}</span>
              <input className="elist-input" value={l.text} aria-label={`${title} ${i + 1}`} aria-invalid={err ? true : undefined}
                onChange={(e) => set(l.key, { text: e.target.value, ...(l.auto ? { keywords: seedKeywords(e.target.value) } : {}) })} />
              {!editing && l.text.trim() && l.keywords.length === 0 && <Flag tone="warn">{S.njNoKeywords}</Flag>}
              <button type="button" className="btn btn-icon btn-sm" title={S.njRemove} aria-label={`${S.njRemove} ${i + 1}`} onClick={() => onChange(lines.filter((x) => x.key !== l.key))}><Icon name="x" size={14} /></button>
              {editing && (
                <div className="nj-line-more">
                  <span className="nj-kw-label">{S.njKeywords}</span>
                  <Chips items={l.keywords} onChange={(k) => set(l.key, { keywords: k, auto: false })} placeholder={S.njAddKeyword} label={`${S.njAddKeyword} ${i + 1}`} />
                </div>
              )}
              {err && <LineError reason={err} />}
            </li>
          );
        })}
      </ul>
      <div className={`elist-row elist-add ${more ? 'nj-more' : ''}`}>
        <span className="elist-n"><Icon name="plus" size={14} /></span>
        <input className="elist-input" value={draft} placeholder={S.njAddLine} aria-label={`${S.njAddLine}: ${title}`} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } }} />
        <button type="button" className="btn btn-icon btn-sm" title={S.njAddLine} aria-label={S.njAddLine} disabled={!draft.trim()} onClick={add}><Icon name="plus" size={14} /></button>
      </div>
    </section>
  );
}

export function StepCriteria({ form, onForm, unitLabel, budgetLabel, units, fixedUnit, podChoices, podRequired, errors, onClearError, busy, pool, onBack, onCreate }: {
  form: Form; onForm: (f: Form) => void; unitLabel: string; /** set only where the tenant config names a position budget */ budgetLabel?: string | null; units: string[]; errors: Errors; onClearError: (list: 'must' | 'nice', key: number) => void;
  fixedUnit?: string; podChoices?: string[]; podRequired?: boolean;
  busy: 'rank' | 'only' | null; /** CVs the rank run would cover, when the server says */ pool: number | null; onBack: () => void; onCreate: (rank: boolean) => void;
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
            {errors.title && <span className="field-err" role="alert" title={errors.title} data-quote>{reasonLine(errors.title).text}</span>}
          </label>
          <label className="field"><span className="nj-label-row"><span className="field-label">{unitLabel}</span></span>
            {fixedUnit ? <input className="input" value={fixedUnit} readOnly /> : podChoices?.length ? (
              <select className="select" value={podChoices.includes(form.unit) ? form.unit : ''} onChange={(e) => onForm({ ...form, unit: e.target.value })} required>
                <option value="" disabled>—</option>
                {podChoices.map((u) => <option key={u} value={u}>{u}</option>)}
              </select>
            ) : <>
              <input className="input" list={`${id}-units`} value={form.unit} onChange={(e) => onForm({ ...form, unit: e.target.value })} />
              <datalist id={`${id}-units`}>{units.map((u) => <option key={u} value={u} />)}</datalist>
            </>}
          </label>
          {budgetLabel && (
            <label className="field"><span className="nj-label-row"><span className="field-label">{budgetLabel}</span></span>
              <input className="input num" data-ds="position-budget" inputMode="numeric" list={`${id}-budget`} value={fmtVnd(form.budgetVnd ?? form.budget?.amount ?? BUDGET_BANDS_VND[2])}
                onChange={(e) => onForm({ ...form, budgetVnd: Number(e.target.value.replace(/\D/g, '')) || 0 })} />
              <datalist id={`${id}-budget`}>{BUDGET_BANDS_VND.map((v) => <option key={v} value={fmtVnd(v)} />)}</datalist>
            </label>
          )}
          <label className="field"><span className="nj-label-row"><span className="field-label">{S.njYears}</span></span>
            <input className="input num" type="number" min={0} max={40} value={form.years} aria-invalid={errors.years ? true : undefined} onChange={(e) => onForm({ ...form, years: e.target.value })} />
          </label>
        </div>
        {errors.years && <span className="field-err" role="alert" title={errors.years} data-quote>{reasonLine(errors.years).text}</span>}
      </Card>

      <div className="nj-cols">
        <Lines title={S.njMust} lines={form.must} onChange={setLines('must')} errors={errors.must} head={errors.mustHead} testId="list" />
        <div className="nj-side">
          <Card title={S.njSkills} count={form.skills.length}>
            <Chips items={form.skills} onChange={(skills) => onForm({ ...form, skills })} placeholder={S.njAddSkill} label={S.njAddSkill} />
          </Card>
          <Card title={S.njNice} count={form.nice.length}>
            <Chips items={form.nice.map((l) => l.text)} label={`${S.njAddLine}: ${S.njNice}`} placeholder={S.njAddLine}
              onChange={(xs) => setLines('nice')(xs.map((t) => form.nice.find((l) => l.text === t) ?? newLine(t)))} />
            {Object.entries(errors.nice).map(([k, text]) => <LineError key={k} reason={text} />)}
          </Card>
        </div>
      </div>

      <div className="nj-foot">
        <Button icon="chevron-left" disabled={busy !== null} onClick={onBack}>{S.back}</Button>
        <span className="grow" />
        {errors.form && <span className="field-err" role="alert" title={errors.form} data-quote>{reasonLine(errors.form).text}</span>}
        {nErr > 0 ? <span className="nj-alert" role="status">{S.njFix(nErr)}</span> : pool !== null && <span className="nj-fact num" data-testid="pool-fact">{S.njPool(pool)}</span>}
        <Button busy={busy === 'only'} disabled={busy !== null || podRequired} onClick={() => onCreate(false)}>{S.njCreateOnly}</Button>
        <Button variant="primary" data-primary icon="list" busy={busy === 'rank'} disabled={busy !== null || podRequired} onClick={() => onCreate(true)}>{S.njCreateRank}</Button>
      </div>
    </>
  );
}
