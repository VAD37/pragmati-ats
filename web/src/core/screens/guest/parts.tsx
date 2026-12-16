// Guest page pieces shared by both body layouts (contract C9, I2, I3). Kit primitives from components/ui; local CSS in styles/guest.css.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { Band, GuestProfile, Line, ScorePart, Span } from '../../types';
import type { GuestMustHave } from '../../types.guest';
import { BandChip, Button, Icon, IngestBadge, MustMeter, Tag } from '../../components/ui';
import { BAND_TEXT, S } from '../../strings';
import { num1, spanLabel } from '../../util';

export const partsOf = (p: GuestProfile): ScorePart[] => (Array.isArray(p.evidence) ? p.evidence : p.evidence?.parts ?? []);
/** "Candidate #01" -> "Candidate". */
export const wordOf = (ref: string): string => ref.replace(/\s*#?\d+\s*$/, '') || ref;
const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ');

/* ---------- view model: one shape whether or not the server sends the v2 fields ---------- */
export interface FactLine { key: string; label: string; value: string; spans: Span[] }
export interface PersonView { must: GuestMustHave[]; met: number; partial: number; total: number; facts: FactLine[]; lines: Line[] }

export function viewOf(p: GuestProfile): PersonView {
  const parts = partsOf(p);
  const part = (k: string) => parts.find((x) => x.part === k);
  const spans = (k: string) => part(k)?.evidence ?? [];
  // Must-haves: the list when sent; else the quotes behind the must-have part, counts read from the reason line.
  const must: GuestMustHave[] = p.must_haves ?? spans('must_haves').map((e, i) => ({ id: `q${i}`, text: e.quote, verdict: 'met', line_id: e.line_id }));
  const counts = /(\d+)\s*\/\s*(\d+) must-haves/.exec(p.reason ?? '');
  const met = p.must_haves ? must.filter((m) => m.verdict === 'met').length : Number(counts?.[1] ?? must.length);
  const total = p.must_haves ? must.length : Number(counts?.[2] ?? must.length);
  const f = p.facts ?? {};
  const pts = (k: string) => { const x = part(k); return x ? `${num1(x.points)} ${S.gOf} ${x.max}` : null; };
  const facts: FactLine[] = [];
  const add = (key: string, label: string, value: string | null) => { if (value) facts.push({ key, label, value, spans: spans(key) }); };
  add('years', S.gYears, f.years ? `${num1(f.years.have)} ${S.gYrs}${f.years.asked != null ? ` · ${num1(f.years.asked)} ${S.gAsked}` : ''}` : pts('years'));
  add('skills', S.gSkills, f.skills ? `${f.skills.met} ${S.gOf} ${f.skills.total}` : pts('skills'));
  add('nice', S.gNice, f.nice ? `${f.nice.met} ${S.gOf} ${f.nice.total}` : pts('nice'));
  // CV: the redacted lines when sent; else every line the evidence cites, once.
  let lines = p.cv_lines ?? [];
  if (!lines.length) {
    const seen = new Set<string>();
    lines = parts.flatMap((x) => x.evidence).filter((e) => !seen.has(e.line_id) && !!seen.add(e.line_id)).map((e) => ({ id: e.line_id, text: e.quote }));
  }
  return { must, met, partial: p.must_haves ? must.filter((m) => m.verdict === 'partial').length : 0, total, facts, lines };
}

/* ---------- small marks ---------- */
/** Masked tokens such as [EMAIL] show as chips, so a cleaned line reads as cleaned, not blurred. */
export function Masked({ text }: { text: string }) {
  return <>{text.split(/(\[[A-Z][A-Z _]{1,24}\])/).map((t, i) => (/^\[[A-Z][A-Z _]{1,24}\]$/.test(t) ? <span key={i} className="gp-mask">{t.slice(1, -1)}</span> : t))}</>;
}

/** Evidence card badge (DS 5.3.3): the one place the band label is spelled out. */
export function BandBadge({ band, score, keyword }: { band: Band; score: number | null; keyword?: boolean }) {
  if (keyword) return <BandChip band={band} keyword />;
  return <span className={`score score-${band.toLowerCase()} gp-badge`} data-testid="band-chip" data-band={band} data-ds="band" title={`Band ${band} · ${BAND_TEXT[band]}`}>{score == null ? band : `${Math.round(score)}%`}</span>;
}

/** An answer as a tag. Full = the DS action literal (feedback card, reason box). `short` = one past-tense word (stepper, list). */
export function AnswerTag({ action, tone, short }: { action: string; tone: 'yes' | 'hold' | 'no'; short?: boolean }) {
  const icon = <Icon name={tone === 'yes' ? 'check' : tone === 'hold' ? 'clock' : 'x'} size={12} />;
  return short
    ? <span className={`gp-ans gp-ans-${tone}`} title={action}>{icon}{S.gDone(action, tone)}</span>
    : <span className={`gp-ans gp-ans-${tone}`} data-ds="answer">{icon}{action}</span>;
}

/** "p1.L2" -> title "Page 1, line 2 of the CV". */
export function citeTitle(lineId: string): string {
  const m = /^p(\d+)\.L(\d+)$/i.exec(lineId);
  return m ? S.gCiteTitle(m[1], m[2]) : S.gCited;
}

/** SIL 4.4 quality pills and the availability mark. Render nothing when the payload has none. */
export function Signals({ p, short }: { p: GuestProfile; short?: boolean }) {
  const c = p.codility; const e = p.english; const a = p.availability;
  const failed = !c && !!p.flags?.includes('assessment_failed');
  if (!c && !e && !a && !failed) return null;
  return (
    <span className="gp-signals">
      {c && <span className={cx('gp-pill', c.passed ? 'gp-pill-ok' : 'gp-pill-bad')} data-ds="codility">{short ? `Codility ${c.score}` : `Codility: ${c.score}/100 (${c.passed ? 'PASS' : 'FAIL'})`}</span>}
      {failed && <span className="gp-pill gp-pill-bad">{S.gAssessFail}</span>}
      {e && <span className="gp-pill" data-ds="english">{short ? e.split(' ')[0] : `English: ${e}`}</span>}
      {a && <span className={cx('gp-pill', a === 'bench' ? 'gp-pill-info' : 'gp-pill-ok')}>{a === 'bench' ? S.gBench : S.gAvailable}</span>}
    </span>
  );
}

/* ---------- must-haves: unmet first under "Missing", one line each, quote and line ref on expand ---------- */
function MustItem({ m, onCite }: { m: GuestMustHave; onCite: (lineId: string) => void }) {
  const [open, setOpen] = useState(false);
  const state = m.verdict === 'met' ? 'met' : m.verdict === 'partial' ? 'part' : 'miss';
  const quote = m.quote && m.quote !== m.text ? m.quote : null;
  return (
    <li className={cx('crit', `crit-${state}`, open && 'open')} data-testid="musthave">
      <div className="gp-crit-row">
        <button type="button" className="crit-line" aria-expanded={quote ? open : undefined} disabled={!quote} onClick={() => setOpen(!open)}>
          <span className="crit-mark">{state === 'met' ? <Icon name="check" size={12} /> : state === 'part' ? <i /> : <Icon name="x" size={12} />}</span>
          <span className="gp-crit-text" data-quote>{m.text}</span>
          {quote && !open && <span className="gp-crit-quote" data-quote><Masked text={quote} /></span>}
        </button>
        {m.line_id && <button type="button" className="gp-cite mono num" data-quote title={citeTitle(m.line_id)} onClick={() => onCite(m.line_id as string)}>{spanLabel(m.line_id)}</button>}
      </div>
      {open && quote && <div className="crit-quote" data-quote><Masked text={quote} /></div>}
    </li>
  );
}

function FactItem({ f, onCite }: { f: FactLine; onCite: (lineId: string) => void }) {
  const [open, setOpen] = useState(false);
  const has = f.spans.length > 0;
  return (
    <li className={cx('crit', open && 'open')}>
      <button type="button" className="crit-line" aria-expanded={has ? open : undefined} disabled={!has} onClick={() => setOpen(!open)}>
        <span className="gp-fact-k">{f.label}</span><span className="gp-fact-v num">{f.value}</span>
        {has && <Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} />}
      </button>
      {open && f.spans.map((e, i) => (
        <div key={i} className="crit-quote gp-fact-quote" data-quote>
          <button type="button" className="gp-cite mono num" title={citeTitle(e.line_id)} onClick={() => onCite(e.line_id)}>{spanLabel(e.line_id)}</button><Masked text={e.quote} />
        </div>
      ))}
    </li>
  );
}

/** AI-EvidenceCard (DS 5.3.3): badge and trust chips in the header band, then must-haves and the three fact lines. */
export function EvidenceCard({ p, v, onCite, note }: { p: GuestProfile; v: PersonView; onCite: (lineId: string) => void; note?: ReactNode }) {
  const [showMet, setShowMet] = useState(false);
  if (p.manual_review) return (
    <section className="gp-card gp-ai">
      <header className="gp-ai-head"><Tag>{S.imManual}</Tag></header>
      <div className="gp-card-body">{S.gNoAssessment}{note}</div>
    </section>
  );
  const partial = v.must.filter((m) => m.verdict === 'partial');
  const met = v.must.filter((m) => m.verdict === 'met');
  const missing = v.must.filter((m) => m.verdict !== 'met' && m.verdict !== 'partial');
  const fold = v.must.length > 6;
  return (
    <section className="gp-card gp-ai">
      <header className="gp-ai-head">
        <BandBadge band={p.band ?? 'D'} score={p.score} keyword={!!p.keyword_only} />
      </header>
      <div className="gp-card-body" data-testid="musthaves">
        {v.total > 0 && <MustMeter met={v.met} total={v.total} partial={v.partial} label={S.gMustHaves} />}
        {missing.length > 0 && (
          <div className="gp-group">
            <h3 className="gp-group-h gp-miss">{S.gMissing}</h3>
            <ul className="crit-list">{missing.map((m) => <MustItem key={m.id} m={m} onCite={onCite} />)}</ul>
          </div>
        )}
        {partial.length > 0 && (
          <div className="gp-group">
            <h3 className="gp-group-h gp-part">{S.gPartial}</h3>
            <ul className="crit-list">{partial.map((m) => <MustItem key={m.id} m={m} onCite={onCite} />)}</ul>
          </div>
        )}
        {met.length > 0 && fold && (
          <button type="button" className="disc-btn" aria-expanded={showMet} onClick={() => setShowMet(!showMet)}>
            <Icon name={showMet ? 'chevron-down' : 'chevron-right'} size={14} /><span>{S.gMet(met.length)}</span>
          </button>
        )}
        {met.length > 0 && (!fold || showMet) && <ul className="crit-list">{met.map((m) => <MustItem key={m.id} m={m} onCite={onCite} />)}</ul>}
        {v.facts.length > 0 && <ul className="crit-list gp-facts">{v.facts.map((f) => <FactItem key={f.key} f={f} onCite={onCite} />)}</ul>}
        {note}
      </div>
    </section>
  );
}

/** Redacted CV viewer (open) or blind profile (always-blind tenants, collapsible). Ingest badge on the header; the cited line is highlighted. */
export function CvCard({ p, v, cite, title, collapsible }: { p: GuestProfile; v: PersonView; cite: { id: string; n: number } | null; title: string; collapsible?: boolean }) {
  const [open, setOpen] = useState(!collapsible);
  const box = useRef<HTMLOListElement>(null);
  useEffect(() => { if (cite) setOpen(true); }, [cite]);
  useEffect(() => {
    if (!cite || !open) return;
    const el = box.current?.querySelector<HTMLElement>(`[data-line="${cite.id}"]`);
    if (el && typeof el.scrollIntoView === 'function') el.scrollIntoView({ block: 'nearest' });
  }, [cite, open]);
  const pages = p.ingest_pages_total ?? p.ingest_pages;
  // A CV read in full needs no badge (its page count sits in the title); a partly read one keeps its warning.
  const badge = p.ingest && p.ingest !== 'complete' ? <IngestBadge ingest={p.ingest} pages={p.ingest_pages} /> : null;
  const parsed = p.ingest === 'complete' && p.ingest_pages && p.ingest_chars ? `Parsed: ${p.ingest_pages}/${pages} pages (${p.ingest_chars.toLocaleString('en-US')} chars)` : '';
  const head = <><Icon name="file" /><h3 className="gp-cv-title">{title}</h3><span className="gp-grow" />{badge}</>;
  return (
    <section className="gp-card gp-cv" title={[parsed, p.masked_count ? S.gMasked(p.masked_count) : ''].filter(Boolean).join(' · ') || undefined}>
      {collapsible
        ? <button type="button" className="gp-cv-head gp-cv-toggle" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name={open ? 'chevron-down' : 'chevron-right'} size={14} />{head}</button>
        : <header className="gp-cv-head">{head}</header>}
      {open && (
        <ol className="gp-lines" ref={box} data-quote>
          {v.lines.map((l) => (
            <li key={l.id} data-line={l.id} className={cx('gp-line', cite?.id === l.id && 'hit')}>
              <span className="gp-line-ref mono num" title={citeTitle(l.id)}>{spanLabel(l.id)}</span><span className="gp-line-text"><Masked text={l.text} /></span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/* ---------- people: a stepper (packet) or a rail list (split) ---------- */
export interface PeopleProps { people: GuestProfile[]; cur: number; onPick: (i: number) => void; answerOf: (ref: string) => ReactNode }

/** DS 3.2 packet: one candidate at a time. "Candidate 1 of 3", previous and next, one pip per person with its score and answer. */
export function PersonStepper({ people, cur, onPick, answerOf }: PeopleProps) {
  const open = people.map((p, i) => (p.held ? -1 : i)).filter((i) => i >= 0);
  const at = open.indexOf(cur);
  const go = (d: number) => { const to = open[at + d]; if (to !== undefined) onPick(to); };
  return (
    <div className="gp-stepper" role="group" aria-label={S.gPeople}>
      <Button variant="icon" icon="chevron-left" title={S.gPrev} disabled={at <= 0} onClick={() => go(-1)} />
      <strong className="gp-step-now num">{S.gPersonOf(wordOf(people[cur]?.ref ?? ''), at + 1, open.length)}</strong>
      <Button variant="icon" icon="chevron-right" title={S.gNext} disabled={at < 0 || at >= open.length - 1} onClick={() => go(1)} />
      <span className="gp-pips">
        {people.map((p, i) => (
          <button key={p.ref} type="button" className="gp-pip" aria-pressed={i === cur} aria-label={p.ref} disabled={!!p.held} onClick={() => onPick(i)}>
            <span className="num">{i + 1}</span>
            {p.held ? <Tag icon="lock">{p.withdrawn ? S.evWithdrawn : S.gHeld}</Tag> : p.manual_review ? <Tag>{S.imManual}</Tag> : <BandChip band={p.band ?? 'D'} score={p.score} size="sm" keyword={!!p.keyword_only} />}
            {answerOf(p.ref)}
          </button>
        ))}
      </span>
    </div>
  );
}

/** SIL 3.2 left rail: anonymised list with the band badge, Codility pill, English tag and availability. */
export function PersonList({ people, cur, onPick, answerOf }: PeopleProps) {
  return (
    <div className="gp-rail" role="group" aria-label={S.gPeople}>
      <ul className="gp-list" data-testid="list">
        {people.map((p, i) => (
          <li key={p.ref}>
            <button type="button" className="gp-item" data-testid="row" aria-pressed={i === cur} disabled={!!p.held} onClick={() => onPick(i)}>
              <span className="gp-item-top">
                <span className="gp-item-name" data-quote><strong>{p.ref}</strong>{p.role ? ` — ${p.role}` : ''}</span>
                {p.held ? <Tag icon="lock">{p.withdrawn ? S.evWithdrawn : S.gHeld}</Tag> : p.manual_review ? <Tag>{S.imManual}</Tag> : <BandChip band={p.band ?? 'D'} score={p.score} keyword={!!p.keyword_only} />}
              </span>
              {!p.held && <span className="gp-item-sub"><Signals p={p} short /><span className="gp-grow" />{answerOf(p.ref)}</span>}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Alias, role and (when sent) the full quality pills, above the evidence card. */
export function PersonHead({ p }: { p: GuestProfile }) {
  return (
    <header className="gp-person">
      <h2 className="gp-person-name" data-quote>{p.ref}{p.role ? <span className="gp-person-role"> — {p.role}</span> : null}</h2>
      <Signals p={p} />
    </header>
  );
}
