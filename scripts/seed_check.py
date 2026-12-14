"""Check that a deployment holds every seeded CV after a demo reset.

Usage: seed_check.py <base_url> <tenant>   e.g. seed_check.py https://ats-carbon.vad37.com carbon
Exit 1 when any job shows fewer CVs than its seed `preloaded` list (a CV failed at ingest).
"""

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def keyword_only(base: str, job: str) -> int | None:
    """Rows scored by keyword rules only (None when the ranked list cannot be read)."""
    req = urllib.request.Request(f"{base}/api/jobs/{job}/ranked", headers={"Cookie": "ats_role=fde", "User-Agent": "ats-seed-check/1"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return sum(bool(x.get("keyword_only")) for x in json.load(r).get("rows", []))
    except Exception:  # noqa: BLE001
        return None


def main(argv: list[str]) -> int:
    base, tenant = argv[1].rstrip("/"), argv[2]
    seed = json.loads((ROOT / "fixtures" / "seed" / f"{tenant}.json").read_text())
    bench = {b["file"] for b in seed.get("bench_rolloffs", [])}  # internal bench CVs show in the bench pane, not in cv_count
    want = {j["id"]: len([f for f in j.get("preloaded", []) if f not in bench]) for j in seed["jobs"]}
    ua = {"User-Agent": "ats-seed-check/1"}
    code = os.environ.get("ATS_OPS_CODE") or os.environ.get("E2E_OPS_CODE")
    cookie = ""
    if code:  # fde sees the restricted-tier job too; without the code the check covers visible jobs only
        login = urllib.request.Request(f"{base}/api/session", data=json.dumps({"role": "fde", "ops_code": code}).encode(),
                                       headers={**ua, "Content-Type": "application/json"})
        with urllib.request.urlopen(login, timeout=20) as r:
            cookie = r.headers.get("Set-Cookie", "").split(";")[0]
    req = urllib.request.Request(f"{base}/api/jobs", headers={**ua, "Cookie": cookie})
    with urllib.request.urlopen(req, timeout=20) as r:
        got = {j["id"]: j["cv_count"] for j in json.load(r)}
    bad = 0
    kw = 0
    for job, n in sorted(want.items()):
        have = got.get(job)
        if have is None and not code:
            print(f"skip {job}: not visible without the ops code")
            continue
        ok = have is not None and have >= n
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {job}: {have} CVs, seed preloads {n}")
        k = keyword_only(base, job)
        kw += k or 0
        if k:
            print(f"warn {job}: {k} preloaded rows are keyword_only (stale fixture AI cache: rebuild with scripts/build_fixture_cache.py)")
    print(f"keyword_only preloaded rows: {kw}" + ("  <- rebuild the fixture cache before the demo" if kw else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
