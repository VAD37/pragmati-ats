// Mock of link security (core/ats_core/linksec.py, docs/ux/v2-api.md "Link security"): access log per link, scope, audit CSV.
// The link objects live in ./index.ts state (persisted per tab); this file only reads and appends to them.

export interface Access { kind: 'open' | 'answer'; result: 'ok' | 'expired' | 'revoked' | 'refused'; at: string; client: string; ip_tag: string; ref?: string | null }
export interface SecLink {
  id: string; shortlist: string; revoked: boolean; expires_at: string; blind: boolean; audience?: string | null; email?: string | null;
  made_at?: string; delivery?: { status: string; at: string | null }; reminded_at?: string; access?: Access[]; replaces?: string | null; revoked_at?: string;
}

const live = (l: SecLink) => !l.revoked && new Date(l.expires_at).getTime() > Date.now();

function client(): string {
  const u = (typeof navigator !== 'undefined' ? navigator.userAgent : '').toLowerCase();
  const fam = u.includes('edg/') ? 'Edge' : u.includes('firefox') ? 'Firefox' : u.includes('chrome') ? 'Chrome' : u.includes('safari') ? 'Safari' : 'Other';
  const os = u.includes('iphone') || u.includes('ipad') ? 'iOS' : u.includes('android') ? 'Android' : u.includes('windows') ? 'Windows' : u.includes('mac os') ? 'macOS' : u.includes('linux') ? 'Linux' : '';
  return os ? `${fam} · ${os}` : fam;
}

export function logAccess(l: SecLink, kind: Access['kind'], result: Access['result'], ref?: string | null) {
  (l.access ??= []).push({ kind, result, at: new Date().toISOString(), client: client(), ip_tag: 'mock0a1b2c3d', ref: ref ?? null });
}

/** The fields every link read carries (scope and use). */
export function secOut(l: SecLink) {
  const opens = (l.access ?? []).filter((a) => a.kind === 'open' && a.result === 'ok');
  return {
    scope: { shortlist_id: l.shortlist, audience: l.audience ?? null, view: l.blind ? 'blind' : 'named', actions: live(l) ? ['read', 'answer'] : [] },
    opens: opens.length, first_opened_at: opens[0]?.at ?? null, last_opened_at: opens[opens.length - 1]?.at ?? null,
    blocked: (l.access ?? []).filter((a) => a.result !== 'ok').length, replaces: l.replaces ?? null,
  };
}

const mask = (a?: string | null) => (a && a.includes('@') ? `${a[0]}***@${a.split('@').pop()}` : '');

/** One CSV row per link event, oldest first (same columns as the API). */
export function auditCsv(links: SecLink[], cell: (v: unknown) => string): string {
  const rows: { at: string; cols: unknown[] }[] = [];
  const add = (at: string | undefined, event: string, l: SecLink, actor: string, result = 'ok', a?: Access) => {
    if (!at) return;
    rows.push({ at, cols: [new Date(at).toISOString().replace(/\.\d{3}Z$/, 'Z'), event, l.id, l.audience ?? '', mask(l.email), actor, result, a?.client ?? '', a?.ip_tag ?? '', a?.ref ?? ''] });
  };
  links.forEach((l) => {
    add(l.made_at, 'sent', l, 'recruiter', l.replaces ? 'reissue' : 'ok');
    if (l.delivery?.at) add(l.delivery.at, 'delivered', l, 'system');
    if (l.reminded_at) add(l.reminded_at, 'reminded', l, 'recruiter');
    if (l.revoked) add(l.revoked_at, 'revoked', l, 'recruiter');
    (l.access ?? []).forEach((a) => add(a.at, a.kind === 'open' ? 'opened' : 'answered', l, 'guest', a.result, a));
    if (!l.revoked && new Date(l.expires_at).getTime() <= Date.now()) add(l.expires_at, 'expired', l, 'system');
  });
  rows.sort((a, b) => a.at.localeCompare(b.at));
  const head = ['time', 'event', 'link_id', 'audience', 'address', 'actor', 'result', 'client', 'ip_tag', 'person'];
  return [head, ...rows.map((r) => r.cols)].map((r) => r.map(cell).join(',')).join('\n') + '\n';
}
