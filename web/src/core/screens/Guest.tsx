// Guest review page /g/:token (contract C9 as amended by I2, I3, J [G], K2, Q3). No rail, no nav, no link into the app.
// One component for both tenants: strip, header, evidence card, must-haves, action bar and states are shared;
// only the body arrangement (packet | split) differs, and it comes from tenant config.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import '../styles/guest.css';
import { api, ApiError } from '../api';
import type { Guest, GuestProfile } from '../types';
import type { GuestGone, GuestLayout } from '../types.guest';
import { useApp } from '../state';
import { Button, Disclosure, EmptyState, ErrorState, Icon, Skeleton, WhyBox } from '../components/ui';
import { guideDone } from '../components/Guide';
import { countdown, fmtTime } from '../util';
import { S } from '../strings';
import { HIRE } from '../strings/hire';
import { AnswerTag, CvCard, EvidenceCard, PersonHead, PersonList, PersonStepper, viewOf } from './guest/parts';

/** The key is in the URL: no Referer leaves this page and no crawler indexes it (contract R3). Removed when the page unmounts. */
function keepKeyPrivate(): () => void {
  const tags = [['referrer', 'no-referrer'], ['robots', 'noindex, nofollow']].map(([name, content]) => {
    const m = Object.assign(document.createElement('meta'), { name, content });
    document.head.appendChild(m);
    return m;
  });
  return () => tags.forEach((m) => m.remove());
}

interface Saved { action: string; reason: string | null; at?: string }
const WHY_MIN = 20;

function goneOf(e: unknown): GuestGone | 'error' {
  const status = (e as { status?: number }).status ?? (e instanceof ApiError ? e.status : 0);
  if (status !== 410 && status !== 404) return 'error';
  try { return ((JSON.parse(String((e as Error).message)) as { detail?: GuestGone }).detail ?? {}) as GuestGone; } catch { return {}; }
}

export function GuestPage() {
  const { token = '' } = useParams();
  const focus = useSearchParams()[0].get('c');  // deep link from the review email (Q3): opens on that person; selecting records nothing
  const { cfg, term, session } = useApp();
  const [g, setG] = useState<Guest | null>(null);
  const [gone, setGone] = useState<GuestGone | 'error' | null>(null);
  const [cur, setCur] = useState(0);
  const [answers, setAnswers] = useState<Record<string, Saved>>({});
  const [ask, setAsk] = useState<string | null>(null);
  const [why, setWhy] = useState('');
  const [changing, setChanging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<{ action: string; reason: string } | null>(null);
  const [cite, setCite] = useState<{ id: string; n: number } | null>(null);
  const [now, setNow] = useState(Date.now());
  const askBox = useRef<HTMLDivElement>(null);

  const load = useCallback(() => {
    setGone(null);
    setG(null); setAsk(null); setWhy(''); setChanging(false); setFailed(null); setCite(null);
    api.guest(token).then((raw) => {
      const d = { ...raw, profiles: raw.profiles.map((p) => (p.withdrawn ? { ...p, held: true } : p)) };  // withdrawn: no data, no answer
      setG(d);
      setAnswers(Object.fromEntries(d.profiles.filter((p) => p.answer).map((p) => [p.ref, p.answer as Saved])));
      const asked = focus ? d.profiles.findIndex((p) => p.ref === focus && !p.held) : -1;
      const first = d.profiles.findIndex((p) => !p.held && !p.answer);
      setCur(asked >= 0 ? asked : first >= 0 ? first : Math.max(0, d.profiles.findIndex((p) => !p.held)));
    }).catch((e: unknown) => setGone(goneOf(e)));
  }, [token, focus]);
  useEffect(load, [load]);
  useEffect(() => keepKeyPrivate(), []);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 30_000); return () => clearInterval(t); }, []);
  useEffect(() => { if (ask) askBox.current?.querySelector<HTMLElement>('textarea, input')?.focus(); }, [ask]);

  const layout: GuestLayout = cfg.guest.layout ?? 'packet';
  const actions = (g?.actions?.length ? g.actions : cfg.ui.guestActions).slice(0, 3);
  const [yes, hold, no] = actions;
  const tone = (a: string) => (a === yes ? 'yes' : a === no ? 'no' : 'hold');
  const p: GuestProfile | undefined = g?.profiles[cur];
  const v = useMemo(() => (p && !p.held ? viewOf(p) : null), [p]);
  const open = g?.profiles.filter((x) => !x.held) ?? [];
  const k = open.filter((x) => answers[x.ref]).length;
  useEffect(() => {
    // Returning to a completed packet after a request to review again should show the reopened decision.
    if (!open.length || k !== open.length || changing || busy || failed || ask) return;
    window.addEventListener('focus', load);
    return () => window.removeEventListener('focus', load);
  }, [open.length, k, changing, busy, failed, ask, load]);
  const brand = cfg.ui.brand;
  const [markA, markB] = brand.wordmark?.includes('|') ? brand.wordmark.split('|') : [brand.productName.split(' ')[0], brand.productName.split(' ').slice(1).join(' ')];
  const footer = term('footer', '');

  /** DS 5.3.3: a written reason before a low-band approval or any refusal; the tenant's own minimum otherwise. */
  // the tenant's own minimum for an action (the server enforces the same); a band C/D approval still asks why (contract)
  const minFor = (a: string): number => Math.max(cfg.guest.reason_min[a] ?? 0, a === yes && (p?.band === 'C' || p?.band === 'D') ? WHY_MIN : 0);

  const save = async (action: string, reason: string) => {
    if (!p || !g) return;
    setBusy(true); setFailed(null);
    try {
      await api.guestAnswer(token, p.ref, action, reason, !!answers[p.ref] || !!p.reset);
    } catch (e) {
      setBusy(false);
      // A person was withdrawn or another tab answered. Reload the current packet, never overwrite an unseen decision.
      const status = (e as { status?: number }).status;
      if (status === 409 || status === 410 || status === 404) load();
      else setFailed({ action, reason });
      return;
    }
    const next = { ...answers, [p.ref]: { action, reason: reason || null, at: new Date().toISOString() } };
    setAnswers(next); setAsk(null); setWhy(''); setChanging(false); setBusy(false); setCite(null);
    if (!session.pilot) guideDone('answer');
    const todo = (i: number) => !g.profiles[i].held && !next[g.profiles[i].ref];
    const idx = g.profiles.map((_, i) => i);
    const to = idx.find((i) => i > cur && todo(i)) ?? idx.find(todo);
    if (to !== undefined) setCur(to);
  };
  const choose = (a: string) => { if (minFor(a) > 0) { setAsk(a); setWhy(''); } else void save(a, ''); };
  const pick = (i: number) => { setCur(i); setAsk(null); setWhy(''); setChanging(false); setFailed(null); setCite(null); };

  const Mark = <span className="gp-mark" data-ds="brand" aria-label={brand.productName}><b>{markA}</b><span>{markB}</span></span>;
  const Foot = footer ? <footer className="gp-foot" data-ds="footer-brand">{footer}</footer> : null;

  if (gone) {
    const info = gone === 'error' ? null : gone;
    const sender = [info?.sender_unit, info?.sender_role].filter(Boolean).join(' · ');
    return (
      <div className="gp" data-layout={layout}>
        <header className="gp-head"><div className="gp-in">{Mark}</div></header>
        <main className="gp-state">
          {info
            ? <EmptyState icon="clock" title={info.status === 'revoked' ? S.gRevoked : S.gExpired}
                action={(sender || info.at) ? <span className="gp-state-facts">{sender && <span>{S.gSentBy} <span data-quote>{sender}</span></span>}{info.at && <time className="num" {...fmtTime(info.at)} />}</span> : undefined} />
            : <ErrorState title={S.gLoadErr} onRetry={load} />}
        </main>
        {Foot}
      </div>
    );
  }
  if (!g) return <div className="gp" data-layout={layout}><main className="gp-state"><Skeleton rows={6} /></main></div>;

  const answerOf = (ref: string) => (answers[ref] ? <AnswerTag short action={answers[ref].action} tone={tone(answers[ref].action)} /> : null);
  // Who sent it, in the tenant's words ("HR, {unit}" or the firm's name); else the firm for an always-blind tenant, the unit otherwise.
  const sender = term('guest_sender', cfg.guest.always_blind ? brand.productName : g.unit || brand.productName).replace('{unit}', g.unit ?? '').replace(/[,\s]+$/, '');
  const mine = p ? answers[p.ref] : undefined;
  const min = ask ? minFor(ask) : 0;
  const ready = why.trim().length >= min;
  const people = { people: g.profiles, cur, onPick: pick, answerOf };
  const note = <>
    {p?.reset && !mine && <div className="gp-note" role="status">{p.reset.kind === 'offer_changed' ? HIRE.offerChanged : HIRE.askedAgain}</div>}
    {!!g.disclosure?.keyword_only_count && <div className="gp-note num">{S.gKeyword(g.disclosure.keyword_only_count, open.length)}</div>}
  </>;
  const onCite = (id: string) => setCite((c) => ({ id, n: (c?.n ?? 0) + 1 }));
  // SIL 3.2 collapsible feedback card: what this reviewer said about the person, kept beside the evidence.
  const feedback = mine && (
    <section className="gp-card gp-feedback">
      <Disclosure label={S.gFeedback} defaultOpen>
        <div className="gp-feedback-row">
          <AnswerTag action={mine.action} tone={tone(mine.action)} />
          {mine.reason && <span className="gp-feedback-why" data-quote>{mine.reason}</span>}
          {mine.at && <time className="gp-feedback-at num" {...fmtTime(mine.at)} />}
        </div>
      </Disclosure>
    </section>
  );

  return (
    <div className="gp" data-layout={layout}>
      <div className="gp-strip" role="status" data-ds="guest-strip" title={fmtTime(g.expires_at).text}><Icon name="lock" size={14} /><span className="num">{term('guest_strip', 'Read-Only Scoped Review · Expires in {expiry}').replace('{expiry}', countdown(g.expires_at, now))}</span></div>
      <header className="gp-head">
        <div className="gp-in">
          {Mark}
          <h1 className="gp-title" data-testid="page-title">
            <span className="gp-pre">{S.gFrom}</span>
            <span className="gp-from" data-quote>{sender}</span>
            {g.audience && <span className="gp-pre gp-sep">{S.gFor}</span>}
            {g.audience && <span className="gp-aud" data-quote>{g.audience}</span>}
            <span className="gp-job gp-sep" data-quote>{g.job_title}</span>
          </h1>
        </div>
      </header>
      <main className={`gp-body gp-${layout}`} data-testid="guest-body">
        {!open.length || !p || !v ? <EmptyState icon="users" title={S.gEmpty} /> : layout === 'packet' ? (
          <>
            <PersonStepper {...people} />
            <div className="two-col">
              <CvCard p={p} v={v} cite={cite} title={S.gRedactedCv} />
              <div className="gp-col"><PersonHead p={p} /><EvidenceCard p={p} v={v} onCite={onCite} note={note} />{feedback}</div>
            </div>
          </>
        ) : (
          <>
            <PersonList {...people} />
            <div className="gp-col gp-canvas"><PersonHead p={p} /><EvidenceCard p={p} v={v} onCite={onCite} note={note} /><CvCard p={p} v={v} cite={cite} title={S.gBlindProfile} collapsible />{feedback}</div>
          </>
        )}
      </main>
      <div className="gp-bottom">
      {Foot}
      <div className="gp-bar">
        <div className="gp-in">
          <div className="gp-bar-left">
            {failed
              ? <span className="gp-fail" role="alert"><Icon name="x" size={14} />{S.gNotSaved}<Button size="sm" icon="refresh" busy={busy} onClick={() => void save(failed.action, failed.reason)}>{S.retry}</Button></span>
              : open.length > 0 && k >= open.length
                ? <strong className="gp-done num"><Icon name="check" size={14} />{S.gAllAnswered(open.length)}</strong>
                : <span className="gp-scope">{g.audience && <span data-quote>{g.audience}</span>}<span className="num">{S.gAnswered(k, open.length)}</span></span>}
          </div>
          {p && !p.held && open.length > 0 && (ask ? (
            <div className="gp-actions">
              <div className="gp-ask" ref={askBox} role="group" aria-label={ask}>
                <AnswerTag action={ask} tone={tone(ask)} />
                {min >= WHY_MIN
                  ? <WhyBox value={why} onChange={setWhy} label={S.gWhy} min={min} rows={2} placeholder={ask === no ? term('guest_reason_hint', S.gReason) : undefined} />
                  : <input className="input" value={why} aria-label={S.gReason} placeholder={term('guest_reason_hint', S.gReason)} onChange={(e) => setWhy(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && ready) void save(ask, why.trim()); }} />}
              </div>
              <Button className="gp-quiet" onClick={() => { setAsk(null); setWhy(''); }}>{S.cancel}</Button>
              <Button variant="primary" icon="send" data-primary busy={busy} disabled={!ready} onClick={() => void save(ask, why.trim())}>{S.gSend}</Button>
            </div>
          ) : mine && !changing ? (
            <div className="gp-actions"><Button icon="refresh" onClick={() => setChanging(true)}>{S.gChange}</Button></div>
          ) : (
            <div className="gp-actions">
              {no && <Button className="gp-quiet" icon="x" disabled={busy} onClick={() => choose(no)}><span data-ds="action">{no}</span></Button>}
              {hold && <Button icon="clock" title={term('guest_hold_hint', S.gHoldHint)} disabled={busy} onClick={() => choose(hold)}><span data-ds="action">{hold}</span></Button>}
              {yes && <Button variant="primary" icon="check" data-primary busy={busy} onClick={() => choose(yes)}><span data-ds="action">{yes}</span></Button>}
            </div>
          ))}
        </div>
      </div>
      </div>
    </div>
  );
}
