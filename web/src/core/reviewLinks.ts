import type { FlowLink } from './types.flow';

const CACHE_KEY = 'ats_link_urls';

export function liveReviewLink(link: FlowLink): boolean {
  return link.status === 'active' && Date.parse(link.expires_at) > Date.now();
}

function cacheEntry(link: FlowLink): string {
  // Demo resets reuse link IDs. The other link facts bind the cached URL to the instance that issued it.
  return JSON.stringify([link.expires_at, link.audience, link.email, link.blind]);
}

export function rememberLink(link: FlowLink, url: string): void {
  try {
    const links = JSON.parse(localStorage.getItem(CACHE_KEY) ?? '{}');
    links[String(link.id)] = { instance: cacheEntry(link), url };
    localStorage.setItem(CACHE_KEY, JSON.stringify(links));
  } catch { /* The current flow can still use its in-memory URL when storage is blocked. */ }
}

export function knownLink(link: FlowLink): string | null {
  if (!liveReviewLink(link)) return null;
  try {
    const saved = JSON.parse(localStorage.getItem(CACHE_KEY) ?? '{}')[String(link.id)];
    return saved?.instance === cacheEntry(link) ? saved.url : null;
  } catch { return null; }
}

export function forgetLink(link: FlowLink): void {
  try {
    const links = JSON.parse(localStorage.getItem(CACHE_KEY) ?? '{}');
    if (links[String(link.id)]?.instance !== cacheEntry(link)) return;
    delete links[String(link.id)];
    localStorage.setItem(CACHE_KEY, JSON.stringify(links));
  } catch { /* There is no usable key when storage is blocked. */ }
}
