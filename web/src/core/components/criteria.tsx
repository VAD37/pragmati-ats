import { useState, type ReactNode } from 'react';
import { Icon } from './Icon';
import { Disclosure } from './primitives';

export interface Criterion { id: string; text: string; verdict: 'met' | 'partial' | 'not_found' | string; quote?: ReactNode }

function Item({ c }: { c: Criterion }) {
  const [open, setOpen] = useState(false);
  const state = c.verdict === 'met' ? 'met' : c.verdict === 'partial' ? 'part' : 'miss';
  const word = state === 'met' ? 'Met' : state === 'part' ? 'Partly met' : 'Not found';
  return (
    <li className={`crit crit-${state} ${open ? 'open' : ''}`}>
      <button type="button" className="crit-line" aria-expanded={c.quote ? open : undefined} disabled={!c.quote} onClick={() => setOpen(!open)} title={c.text}>
        <span className="crit-mark" role="img" aria-label={word}>{state === 'met' ? <Icon name="check" size={12} /> : state === 'part' ? <i /> : <Icon name="x" size={12} />}</span>
        <span className="crit-text">{c.text}</span>
        {c.quote && <Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} />}
      </button>
      {open && c.quote && <div className="crit-quote">{c.quote}</div>}
    </li>
  );
}

/** Evidence pane: unmet first, one truncated line each, quote on expand. Past 6 items the met ones fold behind "n met". */
export function CriteriaList({ items, metLabel = (n: number) => `${n} met` }: { items: Criterion[]; metLabel?: (n: number) => string }) {
  const rank = (c: Criterion) => (c.verdict === 'met' ? 2 : c.verdict === 'partial' ? 1 : 0);
  const sorted = [...items].sort((a, b) => rank(a) - rank(b));
  const fold = items.length > 6;
  const open = fold ? sorted.filter((c) => c.verdict !== 'met') : sorted;
  const met = fold ? sorted.filter((c) => c.verdict === 'met') : [];
  return (
    <div className="crit-wrap">
      <ul className="crit-list">{open.map((c) => <Item key={c.id} c={c} />)}</ul>
      {met.length > 0 && <Disclosure label={metLabel(met.length)}><ul className="crit-list">{met.map((c) => <Item key={c.id} c={c} />)}</ul></Disclosure>}
    </div>
  );
}

/** New-job criteria step: compact one-line editable rows, icon add and remove, count in the heading, scrolls inside its card. */
export function EditableList({ title, items, onChange, placeholder, addLabel = 'Add', removeLabel = 'Remove', max }: {
  title: string; items: string[]; onChange: (items: string[]) => void; placeholder?: string; addLabel?: string; removeLabel?: string; max?: number;
}) {
  const [draft, setDraft] = useState('');
  const add = () => { const v = draft.trim(); if (!v || (max && items.length >= max)) return; onChange([...items, v]); setDraft(''); };
  return (
    <section className="card card-flush elist">
      <header className="card-head"><h2>{title}<span className="count num">{items.length}</span></h2></header>
      <ul className="elist-rows">
        {items.map((it, i) => (
          <li key={i} className="elist-row">
            <span className="elist-n num">{i + 1}</span>
            <input className="elist-input" value={it} aria-label={`${title} ${i + 1}`} onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))} />
            <button type="button" className="btn btn-icon btn-sm" title={removeLabel} aria-label={`${removeLabel} ${i + 1}`} onClick={() => onChange(items.filter((_, j) => j !== i))}><Icon name="x" size={14} /></button>
          </li>
        ))}
      </ul>
      <div className="elist-row elist-add">
        <span className="elist-n"><Icon name="plus" size={14} /></span>
        <input className="elist-input" value={draft} placeholder={placeholder} aria-label={`${addLabel}: ${title}`} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } }} />
        <button type="button" className="btn btn-icon btn-sm" title={addLabel} aria-label={addLabel} disabled={!draft.trim()} onClick={add}><Icon name="plus" size={14} /></button>
      </div>
    </section>
  );
}
