"""Screenshots + visible-text dumps per tenant x screen state, driven by screens.json.
Run: uv run --no-project --with playwright python -I shots.py --label before|r1|r2|after [--only NAME ...] [--tenant default|silico] [--base http://localhost:5191]
Writes shots/<label>/<tenant>-<screen>.png, -full.png and .txt  (tenant is 'default' for Carbon, 'silico' for Silico)."""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, TENANTS, load_config, states
from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--label", default="before"); ap.add_argument("--only", nargs="*")
    ap.add_argument("--tenant", choices=list(TENANTS)); ap.add_argument("--base", default="http://localhost:5191"); ap.add_argument("--config")
    a = ap.parse_args(); base = a.base if a.base.startswith("http") else f"http://localhost:{a.base}"
    out = OUT / "shots" / a.label; out.mkdir(parents=True, exist_ok=True)
    cfg = load_config(a.config); tenants = [a.tenant] if a.tenant else list(TENANTS)
    done = skipped = 0
    with sync_playwright() as pw:
        for t, s, page, skip in states(pw, cfg, tenants, base, a.only):
            stem = out / f"{t}-{s['name']}"
            if skip:
                skipped += 1; print(f"SKIP  {t:8}{s['name']:22}{skip}"); continue
            page.screenshot(path=f"{stem}.png")
            page.screenshot(path=f"{stem}-full.png", full_page=True)
            stem.with_suffix(".txt").write_text(page.inner_text("body"), encoding="utf-8")
            done += 1; print(f"OK    {t:8}{s['name']:22}-> {stem.name}.png / -full.png / .txt")
    print(f"\n{done} captured, {skipped} skipped -> {out}")


main()
