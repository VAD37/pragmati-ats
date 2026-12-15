"""UI gate: per-screen budgets from docs/ux/v2-contract.md, measured per tenant x screen state (config: screens.json).
  uv run --no-project --with playwright python -I tests/ux/metrics.py [--strict] [--only NAME ...] [--tenant default|silico] [--base URL]
Prints a table and one PASS/FAIL line per screen. Writes .agents/local/ux-v2/metrics-latest.json (+ metrics-history/).
Exit code is 0 unless --strict and a target fails or a non-optional screen is SKIPPED."""
import argparse, hashlib, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, TENANTS, as_list, load_config, states
from playwright.sync_api import sync_playwright

# Contract section A, "Banned in visible text". [pattern, case-insensitive?]. Text in [data-quote] / [data-ds] is exempt.
BANNED = [[r"\b(the system|a person|will|you can|nothing was lost|please|by default|in order to|so that|so you)\b", True],
          [r"\b(this (is|was|cv|page|link|deployment)|your (role|answer|ticks)|ask (them|the)|check the|use .+ to)\b", True],
          [r"\b(recommend\w*|reject\w*|hire[sd]?)\b", True],
          [r"[a-z]\. [A-Z]", False],       # two sentences in one string
          [r"[a-z]{3,}\.$", False]]        # a UI string that ends in a full stop
CLICKABLE = 'a[href], button, input:not([type="hidden"]), select, [role="button"], [role="tab"], summary, [tabindex]:not([tabindex="-1"])'
PRIMARY = '[data-primary], [data-testid="primary-action"]'

JS = r"""(a) => {
const VW = innerWidth, VH = innerHeight;
const vis = (el) => { if (!el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
const q = (sels) => { for (const s of sels) { try { if ([...document.querySelectorAll(s)].some(vis)) return s; } catch (e) {} } return null; };
const clipped = (el, r) => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
  const cs = getComputedStyle(p); if (cs.overflow === 'visible' && cs.overflowY === 'visible') continue;
  const pr = p.getBoundingClientRect(); if (r.bottom <= pr.top || r.top >= pr.bottom || r.right <= pr.left || r.left >= pr.right) return true; } return false; };
const shellEls = [...document.querySelectorAll((document.querySelector(a.shell.primary) ? [a.shell.primary] : a.shell.fallback).join(','))];
const inShell = (el) => shellEls.some((s) => s.contains(el));
const scopeSel = q(a.scopeSel), scopeEl = scopeSel ? [...document.querySelectorAll(scopeSel)].find(vis) : null;
const inScope = (el) => !scopeEl || scopeEl.contains(el);
const rowSel = q(a.rowSel), listSel = q(a.listSel);
const rows = (rowSel ? [...document.querySelectorAll(rowSel)].filter((e) => vis(e) && inScope(e)) : []);
const listEl = listSel ? [...document.querySelectorAll(listSel)].filter((e) => vis(e) && inScope(e))[0] : null;
const listTop = listEl ? listEl.getBoundingClientRect().top : rows.length ? rows[0].getBoundingClientRect().top : null;
const inRows = (el) => rows.some((r) => r.contains(el));
const words = (t) => (t.trim() ? t.trim().split(/\s+/).length : 0);
const nodes = [], tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
for (let n; (n = tw.nextNode());) {
  const t = n.textContent.replace(/\s+/g, ' ').trim(), el = n.parentElement;
  if (!t || !el || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION'].includes(el.tagName) || !vis(el)) continue;
  const rg = document.createRange(); rg.selectNodeContents(n); const r = rg.getBoundingClientRect();
  if (!r.width || !r.height || clipped(el, r)) continue;
  nodes.push({t, el, r, shell: inShell(el), ex: !!el.closest('[data-quote], [data-ds]')});
}
const body = nodes.filter((x) => !x.shell && inScope(x.el)), counted = body.filter((x) => !x.ex);   // counted = not exempt
const inView = (r) => r.bottom > 0 && r.top < VH && r.right > 0 && r.left < VW;
const sum = (xs) => xs.reduce((s, x) => s + words(x.t), 0);
const out = {list_selector_used: listSel, row_selector_used: rowSel, scope_used: scopeSel, list_basis: listEl ? 'list' : rows.length ? 'first-row' : 'none',
  shell_words: sum(nodes.filter((x) => x.shell)), words_above_fold: sum(counted.filter((x) => inView(x.r)))};
out.words_above_list = listTop == null ? sum(counted) : sum(counted.filter((x) => x.r.bottom <= listTop + 1 && !(listEl && listEl.contains(x.el))));
const enabled = (e) => !e.disabled && e.getAttribute('aria-disabled') !== 'true';
const click = [...document.querySelectorAll(a.clickable)].filter((e) => vis(e) && enabled(e) && !inShell(e) && inScope(e));
const top = (e) => e.getBoundingClientRect().top;
out.clickables_in_viewport = click.filter((e) => inView(e.getBoundingClientRect())).length;
out.clickables_above_list = listTop == null ? click.length : click.filter((e) => top(e) < listTop && !(listEl && listEl.contains(e))).length;
// primary actions per surface (page, each open drawer/modal), whole document
let surfs = a.surfaces.length ? [...document.querySelectorAll(a.surfaces.join(','))].filter(vis) : [];
surfs = surfs.filter((s) => !surfs.some((o) => o !== s && s.contains(o)));
const prim = [...document.querySelectorAll(a.primary)].filter((e) => vis(e) && enabled(e) && !inShell(e));
const home = (e) => surfs.filter((s) => s.contains(e)).pop();
out.primary_page = prim.filter((e) => !home(e)).length;
out.primary_surfaces = surfs.map((s) => ({surface: s.tagName.toLowerCase() + (s.dataset.testid ? '#' + s.dataset.testid : ''), n: prim.filter((e) => home(e) === s).length}));
// rows (first 10)
const cnt = (r, s) => [...r.querySelectorAll(s)].filter(vis).length;
out.rows_found = rows.length;
out.rows = rows.slice(0, 10).map((r) => ({words: sum(counted.filter((x) => r.contains(x.el))), flags: cnt(r, '[data-testid="flag"]'), tags: cnt(r, '[data-testid="tag"]'), band_chips: cnt(r, '[data-testid="band-chip"]')}));
const mx = (k) => Math.max(0, ...out.rows.map((r) => r[k]));
out.row_words_max = mx('words'); out.row_flags_max = mx('flags'); out.row_tags_max = mx('tags');
out.rows_bad_band_chip = out.rows.filter((r) => r.band_chips !== 1).length;
// duplicates, banned patterns, long strings (exempt nodes are already out of `counted`)
const c = {}; counted.filter((x) => !inRows(x.el) && words(x.t) >= 3).forEach((x) => { c[x.t] = (c[x.t] || 0) + 1; });
out.duplicate_strings = Object.entries(c).filter(([, k]) => k > 1).map(([t, k]) => `${k}x ${t.slice(0, 90)}`);
const res = a.banned.map(([s, i]) => new RegExp(s, i ? 'i' : '')); out.banned = [];
counted.forEach((x) => { const h = res.find((re) => re.test(x.t)); if (h) out.banned.push(`/${h.source.slice(0, 30)}/ ${x.t.slice(0, 100)}`); });
out.long_strings = counted.filter((x) => words(x.t) > a.maxWords).map((x) => `${words(x.t)}w ${x.t.slice(0, 90)}`);
// DOM shape: tag + data-testid, no text or classes, shell excluded, repeated rows and identical siblings collapsed
const rowSet = new Set(rows), exempt = new Set(a.shapeExempt.length ? [...document.querySelectorAll(a.shapeExempt.join(','))] : []);
// shape_optional: a block that exists only when the data has something to say (e.g. a facts list); left out of the shape on both tenants
const optional = new Set(a.shapeOptional.length ? [...document.querySelectorAll(a.shapeOptional.join(','))] : []);
const shape = (el) => { const kids = []; let prev = null, seenRow = false;
  for (const k of el.children) {
    if (['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(k.tagName) || !vis(k) || inShell(k) || optional.has(k)) continue;
    if (rowSet.has(k)) { if (seenRow) continue; seenRow = true; }
    const node = [k.tagName.toLowerCase() + (k.dataset.testid ? '#' + k.dataset.testid : '') + (exempt.has(k) ? '#exempt' : ''), k.tagName === 'svg' || exempt.has(k) ? [] : shape(k)];
    const s = JSON.stringify(node); if (s === prev) continue; prev = s; kids.push(node); }
  return kids; };
out.shape = ['body', shape(document.body)];
return out; }"""


def measure(page, cfg, screen):
    d = {**cfg.get("defaults", {}), **{k: v for k, v in screen.items() if k in ("list_selector", "row_selector", "scope", "shape_exempt", "shape_optional")}}
    args = {"shell": cfg["shell"], "rowSel": as_list(d.get("row_selector")), "listSel": as_list(d.get("list_selector")), "scopeSel": as_list(d.get("scope")),
            "shapeExempt": as_list(d.get("shape_exempt")), "shapeOptional": as_list(d.get("shape_optional")), "surfaces": cfg.get("surfaces", []), "primary": PRIMARY, "clickable": CLICKABLE,
            "banned": BANNED, "maxWords": budget(cfg, screen)["max_string_words"]}
    m = page.evaluate(JS, args)
    shape = m.pop("shape"); m["dom_shape_hash"] = hashlib.sha1(json.dumps(shape).encode()).hexdigest()[:10]
    return m, shape


def budget(cfg, screen):
    return {**cfg.get("budget", {}), **screen.get("budget", {})}


def first_diff(a, b, path="body"):
    if a[0] != b[0]: return f"{path}: <{a[0]}> vs <{b[0]}>"
    ka, kb = a[1], b[1]
    for i in range(max(len(ka), len(kb))):
        if i >= len(ka) or i >= len(kb):
            return f"{path}>{(ka if i < len(ka) else kb)[i][0]}[{i}] only in {'first' if i < len(ka) else 'second'} tenant"
        d = first_diff(ka[i], kb[i], f"{path}>{ka[i][0]}[{i}]")
        if d: return d
    return None


def evaluate(m, b):
    """Return a list of (label, got, ok) for one measured screen state."""
    r = []
    def le(key, got, lim):
        if lim is not None and got is not None: r.append((f"{key} <= {lim}", got, got <= lim))
    le("words_above_list", m["words_above_list"], b.get("words_above_list")); le("clickables_above_list", m["clickables_above_list"], b.get("clickables_above_list"))
    if m["rows_found"]:
        le("row_words", m["row_words_max"], b.get("row_words")); le("row_flags", m["row_flags_max"], b.get("row_flags")); le("row_tags", m["row_tags_max"], b.get("row_tags"))
        if b.get("row_band_chips") is not None: r.append((f"rows without exactly {b['row_band_chips']} band chip", m["rows_bad_band_chip"], m["rows_bad_band_chip"] == 0))
    lo, hi = b.get("primary", [1, 1])
    r.append((f"primary on page {lo}..{hi}", m["primary_page"], lo <= m["primary_page"] <= hi))
    for s in m["primary_surfaces"]: r.append((f"primary in {s['surface']} == 1", s["n"], s["n"] == 1))
    r += [("duplicates == 0", len(m["duplicate_strings"]), not m["duplicate_strings"]), ("banned patterns == 0", len(m["banned"]), not m["banned"]),
          (f"strings over {b['max_string_words']} words == 0", len(m["long_strings"]), not m["long_strings"])]
    if b.get("shape", True) and m.get("shape_vs_tenants") in ("SAME", "DIFF"): r.append(("shape SAME across tenants", m["shape_vs_tenants"], m["shape_vs_tenants"] == "SAME"))
    return r


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", nargs="*"); ap.add_argument("--tenant", choices=list(TENANTS)); ap.add_argument("--strict", action="store_true")
    ap.add_argument("--base", default="http://localhost:5191"); ap.add_argument("--config"); ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(); base = a.base if a.base.startswith("http") else f"http://localhost:{a.base}"
    cfg = load_config(a.config); tenants = [a.tenant] if a.tenant else list(TENANTS)
    scr = {s["name"]: s for s in cfg["screens"]}; names = [n for n in scr if not a.only or n in a.only]
    res, shapes = {t: {} for t in tenants}, {}
    with sync_playwright() as pw:
        for t, s, page, skip in states(pw, cfg, tenants, base, a.only):
            if skip: res[t][s["name"]] = {"skipped": skip}; continue
            try: m, shape = measure(page, cfg, s)
            except Exception as e: res[t][s["name"]] = {"skipped": f"measure failed: {e}"[:140]}; continue
            res[t][s["name"]] = m; shapes[(t, s["name"])] = shape
    for n in names:   # compare page-body DOM shape across tenants
        sh = [shapes.get((t, n)) for t in tenants]
        for t in tenants:
            m = res[t].get(n, {})
            if "skipped" in m: continue
            d = first_diff(sh[0], sh[1]) if len(tenants) == 2 and all(sh) else "n/a"
            m["shape_vs_tenants"] = "n/a" if d == "n/a" else "DIFF" if d else "SAME"; m["shape_first_diff"] = d if d != "n/a" else None
    cols = [("shell_words", "shell"), ("words_above_fold", "fold"), ("words_above_list", "wAbvL"), ("clickables_above_list", "clAbvL"), ("clickables_in_viewport", "clVP"),
            ("primary", "prim"), ("row_words_max", "rowW"), ("row_flags_max", "rowF"), ("row_tags_max", "rowT"), ("rows_bad_band_chip", "noBand"), ("dom_shape_hash", "hash"), ("shape_vs_tenants", "shape")]
    for t in tenants:
        for n in names:
            m = res[t].get(n, {})
            if "primary_page" in m: m["primary"] = "+".join([str(m["primary_page"])] + [str(x["n"]) for x in m["primary_surfaces"]])
    print(f"{'tenant':8}{'screen':22}" + "".join(f"{c[1]:>{11 if c[0] == 'dom_shape_hash' else 7}}" for c in cols) + "  dup  ban  long")
    for t in tenants:
        for n in names:
            m = res[t].get(n, {})
            if "skipped" in m: print(f"{TENANTS[t]['label']:8}{n:22}SKIPPED: {m['skipped']}"); continue
            print(f"{TENANTS[t]['label']:8}{n:22}" + "".join(f"{str(m.get(c[0], '-')):>{11 if c[0] == 'dom_shape_hash' else 7}}" for c in cols) + f"{len(m['duplicate_strings']):5}{len(m['banned']):5}{len(m['long_strings']):6}")
    print("\nDetails (max 10 each):")
    for t in tenants:
        for n in names:
            m = res[t].get(n, {})
            for lab in ("duplicate_strings", "banned", "long_strings"):
                for x in m.get(lab, [])[:10]: print(f"  [{TENANTS[t]['label']} {n}] {lab}: {x}")
            if m.get("shape_vs_tenants") == "DIFF" and t == tenants[0]: print(f"  [{n}] shape DIFF at {m['shape_first_diff']}")
    print(); failing = skipped_req = 0
    for t in tenants:
        for n in names:
            m, sc = res[t].get(n, {}), scr[n]
            if "skipped" in m:
                opt = sc.get("optional"); skipped_req += 0 if opt else 1
                print(f"{'SKIP' if opt else 'FAIL'}  {TENANTS[t]['label']:7} {n}: {'optional, ' if opt else ''}skipped ({m['skipped']})"); continue
            if sc.get("gate") is False: print(f"INFO  {TENANTS[t]['label']:7} {n}: measured, not gated"); continue
            rows = evaluate(m, budget(cfg, sc)); bad = [f"{l} (got {v})" for l, v, ok in rows if not ok]; failing += len(bad)
            print(f"{'FAIL' if bad else 'PASS'}  {TENANTS[t]['label']:7} {n}: " + ("; ".join(bad) if bad else f"{len(rows)} targets"))
    ok = not failing and not skipped_req
    print(f"\nUX GATE: {'PASS' if ok else 'FAIL'} ({failing} failing targets, {skipped_req} required screens skipped)")
    if not a.no_write:
        out = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "base": base, "gate": ok, "results": res}
        OUT.mkdir(parents=True, exist_ok=True); (OUT / "metrics-history").mkdir(exist_ok=True)
        (OUT / "metrics-latest.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        (OUT / "metrics-history" / f"metrics-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    sys.exit(0 if ok or not a.strict else 1)


main()
