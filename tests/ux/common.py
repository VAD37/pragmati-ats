"""Shared helpers for metrics.py and shots.py: config loading and the screen-state runner.

Everything UI-specific lives in screens.json. A selector may be a string or a list of
fallback alternatives (first one with a visible match wins). Playwright's `text=...` works.
"""
import json, os, re, time
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent          # tests/ux: scripts and screens.json
ROOT = HERE.parents[1]                           # repo (or clean worktree) root
OUT = Path(os.environ.get("UX_OUT") or ROOT / ".agents" / "local" / "ux-v2")   # outputs (gitignored)
TENANTS = {"default": {"viewport": {"width": 1366, "height": 768}, "label": "Carbon"},
           "silico": {"viewport": {"width": 1440, "height": 900}, "label": "Silico"}}


def load_config(path=None):
    return json.loads(Path(path or HERE / "screens.json").read_text(encoding="utf-8"))


def as_list(sel):
    return [] if not sel else ([sel] if isinstance(sel, str) else list(sel))


def vis(alt):  # only visible matches
    return alt if ">> visible=true" in alt else alt + " >> visible=true"


def pick(page, sel, wait_ms=5000):
    """Return the first alternative of `sel` that has a visible match, polling up to wait_ms."""
    alts = as_list(sel)
    end = time.time() + wait_ms / 1000
    while True:
        for a in alts:
            try:
                if page.locator(vis(a)).count() > 0:
                    return a
            except Exception:
                pass
        if time.time() > end:
            return None
        page.wait_for_timeout(150)


def fmt(v, vars_):
    return re.sub(r"\{(\w+)\}", lambda m: str(vars_.get(m.group(1), m.group(0))), v) if isinstance(v, str) else v


def run_steps(page, steps, vars_):
    """Run config steps. Returns None if ok, else a skip reason."""
    for st in steps or []:
        opt = st.get("optional")
        try:
            if "click" in st:
                a = pick(page, fmt(st["click"], vars_) if isinstance(st["click"], str) else st["click"])
                if a is None:
                    if opt: continue
                    return f"click target not found: {st['click']}"
                page.locator(vis(a)).first.click(timeout=3000)
            elif "check" in st:
                a = pick(page, st["check"])
                if a is None:
                    if opt: continue
                    return f"check target not found: {st['check']}"
                loc = page.locator(vis(a))
                for i in range(min(loc.count(), int(st.get("limit", 1)))):
                    loc.nth(i).check(timeout=3000)
            elif "fill" in st:
                a = pick(page, st["fill"][0])
                if a is None:
                    if opt: continue
                    return f"fill target not found: {st['fill'][0]}"
                page.locator(vis(a)).first.fill(fmt(st["fill"][1], vars_), timeout=3000)
            elif "press" in st:
                page.keyboard.press(st["press"])
            elif "wait" in st:
                page.wait_for_timeout(int(st["wait"]))
            elif "copy_to" in st:  # read clipboard after a "Copy link" click into vars_[name]
                vars_[st["copy_to"]] = page.evaluate("navigator.clipboard.readText()")
            elif "nav" in st:  # client-side navigation: keeps in-memory mock state
                p = urlparse(fmt(st["nav"], vars_)).path
                page.evaluate("p => { history.pushState({}, '', p); dispatchEvent(new PopStateEvent('popstate')); }", p)
                page.wait_for_timeout(500)
            page.wait_for_timeout(int(st.get("settle", 250)))
        except Exception as e:  # noqa: BLE001
            if opt: continue
            return f"step {json.dumps(st)[:80]} failed: {type(e).__name__}"
    return None


def resolve_first_job(page, base):
    """Find the first job id: where '/' lands, else the first /jobs/<id> link."""
    page.goto(base + "/", wait_until="domcontentloaded"); page.wait_for_timeout(1200)
    m = re.match(r"^/jobs/([^/]+)$", urlparse(page.url).path)
    if m and m.group(1) != "new":
        return m.group(1)
    for h in page.eval_on_selector_all("a[href^='/jobs/']", "els => els.map(e => e.getAttribute('href'))"):
        m = re.match(r"^/jobs/([^/?#]+)(?:[?#].*)?$", h or "")
        if m and m.group(1) != "new":
            return m.group(1)
    try:  # Home rows may be click targets, not links
        page.locator("[data-testid='row'] >> visible=true").first.click(timeout=2000); page.wait_for_timeout(600)
        m = re.match(r"^/jobs/([^/]+)$", urlparse(page.url).path)
        return m.group(1) if m and m.group(1) != "new" else None
    except Exception:
        return None


def open_state(ctx, base, s, vars_, settle):
    """Open one screen state in a fresh page. Returns (page, skip_reason or None)."""
    page = ctx.new_page(); reason = None
    try:
        v = dict(vars_)
        page.goto(base + fmt(s["path"], v), wait_until="domcontentloaded"); page.wait_for_timeout(settle)
        exp = s.get("expect_path"); want = fmt(exp or s["path"], v)
        if exp != "*" and urlparse(page.url).path != want:
            reason = f"redirected: wanted {want}, got {urlparse(page.url).path}"
        if not reason and not page.evaluate("document.body.innerText.trim().length"):
            reason = "blank page (build error or crash; see vite.log)"
        reason = reason or run_steps(page, s.get("steps"), v)
        for r in as_list(s.get("require")):
            if not reason and pick(page, r, 2000) is None:
                reason = f"required element missing: {r}"
    except Exception as e:  # noqa: BLE001
        reason = f"{type(e).__name__}: {str(e)[:80]}"
    return page, reason


def states(pw, cfg, tenants, base, only=None):
    """Yield (tenant, screen, page, skip_reason). One context per tenant, one fresh page per state.
    The page is open (and valid) while the caller handles the yielded state."""
    sel_screens = [s for s in cfg["screens"] if not only or s["name"] in only]
    settle = cfg.get("settle_ms", 900)
    browser = pw.chromium.launch()
    try:
        for t in tenants:
            ctx = browser.new_context(viewport=TENANTS[t]["viewport"])
            try:
                ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
            except Exception:
                pass
            boot = ctx.new_page()
            boot.goto(f"{base}/?tenant={t}", wait_until="domcontentloaded"); boot.wait_for_timeout(1200)
            run_steps(boot, cfg.get("boot_steps"), {})   # e.g. language toggle to EN (budgets are measured in EN)
            vars_ = {"first_job": cfg.get("vars", {}).get("first_job") or resolve_first_job(boot, base) or "job-1"}
            boot.close()
            for s in sel_screens:
                for attempt in (1, 2):   # one retry for flaky step timing; redirects and missing routes are final
                    page, reason = open_state(ctx, base, s, vars_, settle)
                    if reason is None or attempt == 2 or reason.startswith(("redirected", "required", "blank")):
                        break
                    page.close()
                try:
                    yield t, s, page, reason
                finally:
                    page.close()
            ctx.close()
    finally:
        browser.close()
