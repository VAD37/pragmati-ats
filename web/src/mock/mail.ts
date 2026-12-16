// Mock of the review email routes (docs/ux/v2-api.md, "Review email"). A small copy of core/ats_core/mailtpl.py with the two
// tenants' templates inlined; enough for the screens to show a real-looking email. Not part of the shared core.
import type { LinkMail } from '../core/types.mail';

type Tenant = 'default' | 'silico';
export interface MailPerson { ref: string; label: string; score: number | null; met: number; total: number; flag: string | null; canOpen: boolean }
export type StoredMail = Pick<LinkMail, 'subject' | 'text' | 'html' | 'mask'>;
interface MailShortlist { job_title: string; unit: string; years?: number; musts: string[]; sourceRef?: string | null; people: MailPerson[] }
interface MailLink { token: string; audience: string | null; blind: boolean; made_at?: string; expires_at: string; delivery?: { status: string; at: string | null }; status?: LinkMail['status']; mail?: StoredMail }
export interface MailCtx {
  tenant: Tenant;
  /** The shortlist as the email shows it, or null when unknown. */
  shortlist: (sid: string, blind: boolean) => MailShortlist | null;
  /** One link of a shortlist with its token, or null. */
  link: (sid: string, lid: string) => MailLink | null;
}

const ESC: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;' };
const h = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
const when = (iso: string, t: Tenant) => {
  const off = t === 'default' ? 7 : 0; const d = new Date(new Date(iso).getTime() + off * 3_600_000);
  const day = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getUTCDay()]; const mon = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.getUTCMonth()];
  const p = (n: number) => String(n).padStart(2, '0');
  return `${day} ${d.getUTCDate()} ${mon}, ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} ${off ? 'ICT' : 'UTC'}`;
};

const TPL = {
  default: {
    brand: 'Carbon Bank · TalentFlow', accent: '#0f766e', sender: (u: string) => `HR Recruitment, ${u}`, people: 'Candidates', job: 'Requisition',
    footer: 'Carbon Bank · Pragmati TalentFlow HCM · read-only link, no account needed',
    note: 'Opening a link records nothing. A decision is saved only when you choose it on the page.',
    aud: {
      'Branch Manager': { subject: (j: string, u: string) => `Approve for interview: ${j}, ${u}`, lead: (n: number, j: string, u: string) => `${n} ${n === 1 ? 'candidate' : 'candidates'} for ${j}, ${u}.`,
        ask: 'Approve each candidate for interview, hold, or decline.', facts: [], checks: [] as string[] },
      'Risk Committee': { subject: (j: string, _u: string, n = 0, ref = '') => `Risk decision: ${j} · ${n} ${n === 1 ? 'candidate' : 'candidates'} · ${ref}`, lead: (n: number, j: string, u: string) => `${n} ${n === 1 ? 'candidate' : 'candidates'} for ${j}, ${u}. A risk decision is needed before interview.`,
        ask: 'Per candidate: approve, hold for changes, or decline with a reason.', facts: ['Audit ref {ref}'],
        checks: ["Each must-have against the quoted line in the candidate's own CV", 'Flags raised at screening (failed assessment, partly read CV)', "Fit for the grade and the unit's risk limits", 'A decline carries a reason of 20 characters or more'] },
    } as Record<string, { subject: (j: string, u: string, n?: number, ref?: string) => string; lead: (n: number, j: string, u: string) => string; ask: string; facts: string[]; checks: string[] }>,
  },
  silico: {
    brand: 'SILICO TALENT', accent: '#2563eb', sender: (u: string) => `Silico Talent, ${u} delivery team`, people: 'Engineers', job: 'Role', footer: 'Silico Talent Platform',
    note: 'Blind profiles: no names, contact details or employer names. Opening a link records nothing; an answer is saved when you choose it on the page.',
    aud: {
      default: { subject: (j: string, _u: string, n = 0) => `${n} ${n === 1 ? 'engineer' : 'engineers'} for ${j}`, lead: (n: number, j: string, u: string) => `${n} ${n === 1 ? 'engineer' : 'engineers'} for ${j}, ${u}. Profiles are blind.`,
        ask: 'For each engineer: request an interview, hold, or pass.', facts: [] as string[], checks: [] as string[] },
    } as Record<string, { subject: (j: string, u: string, n?: number, ref?: string) => string; lead: (n: number, j: string, u: string) => string; ask: string; facts: string[]; checks: string[] }>,
  },
};

function render(t: Tenant, sid: string, audience: string, sl: MailShortlist, base: string, token: string, made: string, expires: string) {
  const c = TPL[t]; const a = c.aud[audience] ?? Object.values(c.aud)[0]; const n = sl.people.length; const ref = `SL-${sid.replace(/\D/g, '').padStart(4, '0')}`;
  const url = `${base}/g/${token}`;
  const answerBy = when(new Date(Math.min(new Date(made).getTime() + 48 * 3_600_000, new Date(expires).getTime())).toISOString(), t);
  const job = [sl.years ? `${sl.job_title} · ${sl.years}+ years` : sl.job_title];
  if (sl.sourceRef) job.push(`${t === 'silico' ? 'Demand' : 'Ref'} ${sl.sourceRef}`);
  if (sl.musts.length) job.push(`Must-haves: ${sl.musts.join('; ')}`);
  job.push(...a.facts.map((f) => f.replace('{ref}', ref)));
  const line = (p: MailPerson) => [p.label, p.score != null ? `${p.score}%` : '', p.total ? `must-haves ${p.met} of ${p.total}` : '', p.flag ?? ''].filter(Boolean).join(' · ');
  const deep = (p: MailPerson) => `${url}?c=${encodeURIComponent(p.ref)}`;
  const subject = a.subject(sl.job_title, sl.unit, n, ref);
  const dates = `Answer by ${answerBy} · Link expires ${when(expires, t)}`;
  const text = [`${audience},`, '', a.lead(n, sl.job_title, sl.unit), a.ask, dates, '', `Open shortlist: ${url}`, '', c.job, ...job.map((x) => `- ${x}`), '', `${c.people} (${n})`,
    ...sl.people.flatMap((p, i) => [`${i + 1}. ${line(p)}`, ...(p.canOpen ? [`   ${deep(p)}`] : [])]), ...(a.checks.length ? ['', 'The committee checks', ...a.checks.map((x) => `- ${x}`)] : []),
    '', c.note, '', c.sender(sl.unit), c.footer].join('\n') + '\n';
  const li = (xs: string[]) => xs.map((x) => `<li style="margin:2px 0">${h(x)}</li>`).join('');
  const rows = sl.people.map((p, i) => {
    const open = p.canOpen ? `<a href="${h(deep(p))}" style="color:${c.accent};font-weight:600;text-decoration:none">Open</a>` : '';
    return `<tr><td style="padding:8px 0;border-top:1px solid #E5E7EB;font-size:14px">${i + 1}. <strong>${h(p.label)}</strong><div style="color:#4B5563;font-size:13px">${h([p.score != null ? `${p.score}%` : '', p.total ? `must-haves ${p.met} of ${p.total}` : ''].filter(Boolean).join(' · '))}</div>${p.flag ? `<div style="color:#9A3412;font-size:13px">${h(p.flag)}</div>` : ''}</td><td style="padding:8px 0;border-top:1px solid #E5E7EB;text-align:right">${open}</td></tr>`;
  }).join('');
  const html = `<div style="font-family:Arial,Helvetica,sans-serif;color:#111827;background:#F3F4F6;padding:16px"><table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;margin:0 auto;background:#FFFFFF;border-radius:6px">`
    + `<tr><td style="padding:14px 24px;border-bottom:3px solid ${c.accent};font-weight:700;letter-spacing:.04em;color:${c.accent}">${h(c.brand)}</td></tr><tr><td style="padding:0 24px">`
    + `<p style="margin:16px 0 8px">${h(audience)},</p><p style="margin:0 0 8px">${h(a.lead(n, sl.job_title, sl.unit))}</p><p style="margin:0 0 8px;font-weight:600">${h(a.ask)}</p><p style="margin:0 0 16px;color:#4B5563;font-size:13px">${h(dates)}</p>`
    + `<p style="margin:0 0 16px"><a href="${h(url)}" style="display:inline-block;background:${c.accent};color:#FFFFFF;padding:10px 18px;border-radius:4px;font-weight:700;text-decoration:none">Open shortlist</a></p>`
    + `<p style="margin:8px 0 4px;font-weight:700">${h(c.job)}</p><ul style="margin:0 0 12px;padding-left:18px;font-size:14px">${li(job)}</ul>`
    + `<p style="margin:8px 0 4px;font-weight:700">${h(c.people)} (${n})</p><table role="presentation" width="100%" cellpadding="0" cellspacing="0">${rows}</table>`
    + (a.checks.length ? `<p style="margin:16px 0 4px;font-weight:700">The committee checks</p><ul style="margin:0 0 12px;padding-left:18px;font-size:14px">${li(a.checks)}</ul>` : '')
    + `<p style="margin:16px 0 0;color:#4B5563;font-size:13px">${h(c.note)}</p><p style="margin:16px 0;font-size:14px">${h(c.sender(sl.unit))}</p></td></tr>`
    + `<tr><td style="padding:10px 24px;border-top:1px solid #E5E7EB;color:#6B7280;font-size:12px">${h(c.footer)}</td></tr></table></div>`;
  return { subject, text, html };
}

const fail = (status: number, detail: string) => Object.assign(new Error(JSON.stringify({ detail })), { status });
const origin = () => typeof window !== 'undefined' ? window.location.origin : '';

export function snapshotMail(ctx: MailCtx, sid: string, link: Pick<MailLink, 'token' | 'audience' | 'blind' | 'made_at' | 'expires_at'>,
  mask = `${link.token.slice(0, 3)}…`): StoredMail | undefined {
  const sl = ctx.shortlist(sid, link.blind);
  if (!link.audience || !sl) return undefined;
  return { ...render(ctx.tenant, sid, link.audience, sl, origin(), mask, link.made_at ?? new Date().toISOString(), link.expires_at), mask };
}

/** The review email routes, or undefined when the path is not one of them. */
export function mailMock(method: string, pathname: string, b: Record<string, unknown>, role: string, ctx: MailCtx): unknown {
  let m: RegExpExecArray | null;
  if ((m = /^\/api\/shortlists\/([^/]+)\/mail-preview$/.exec(pathname)) && method === 'POST') {
    if (role === 'viewer') throw fail(403, 'viewer is read-only: pick a role to make changes');
    const hours = Number(b.expiry_hours ?? 72); if (![24, 48, 72].includes(hours)) throw fail(400, 'expiry_hours must be 24, 48 or 72');
    const blind = ctx.tenant === 'silico' || !!b.blind; const sl = ctx.shortlist(m[1], blind); if (!sl) throw fail(404, 'shortlist not found');
    const now = new Date().toISOString(); const aud = String(b.audience ?? '');
    return { ...render(ctx.tenant, m[1], aud, sl, origin(), 'preview', now, new Date(Date.now() + hours * 3_600_000).toISOString()), audience: aud || null, blind };
  }
  if ((m = /^\/api\/shortlists\/([^/]+)\/links\/([^/]+)\/mail$/.exec(pathname)) && method === 'GET') {
    const l = ctx.link(m[1], m[2]); if (!l || !l.audience) throw fail(404, 'no review email for this link');
    const r = l.status === 'active' || !l.mail ? snapshotMail(ctx, m[1], l, l.mail?.mask ?? '…') : l.mail;
    if (!r) throw fail(404, 'shortlist not found');
    return { link_id: m[2], audience: l.audience, ...r, status: l.status, stored: !!l.mail, delivery: l.delivery ?? { status: 'none', at: null } };
  }
  return undefined;
}
