#!/usr/bin/env python3
"""Read-only smoke of a live deployment: GET requests only. No uploads, no resets, no kill-switch toggles, no AI.

Usage: live_smoke.py <base_url> [tenant]
Env:   ATS_LIVE_COOKIE   full Cookie header for an FDE session, when the API needs a login (else job checks are skipped with a note)
       ATS_GUEST_URL     an existing guest link to open (GET) and check it renders
Exit 1 when any check fails.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


def get(url: str, cookie: str | None = None) -> tuple[int, str]:
    h = {"User-Agent": "ats-live-smoke/1", "Cache-Control": "no-cache"}
    if cookie:
        h["Cookie"] = cookie
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h, method="GET"), timeout=20) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001
        return 0, str(e)


def main(argv: list[str]) -> int:
    base = argv[1].rstrip("/")
    cookie = os.environ.get("ATS_LIVE_COOKIE")
    bad = 0

    def check(name: str, ok: bool, note: str = "") -> None:
        nonlocal bad
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name} {note}")

    s, body = get(base + "/")
    check("page loads", s == 200 and "<div id=" in body.lower(), f"({s})")
    s, body = get(base + "/api/health")
    check("health", s == 200, f"({s})")
    s, body = get(base + "/deploy-version")
    check("deploy-version", s == 200 and bool(body.strip()), f"({body.strip()[:12]})")
    s, body = get(base + "/api/jobs", cookie or "ats_role=fde")
    if s in (401, 403):
        print("skip jobs and ranked list: the API needs a login (set ATS_LIVE_COOKIE)")
    else:
        jobs = json.loads(body) if s == 200 else []
        check("jobs list", s == 200 and bool(jobs), f"({s}, {len(jobs)} jobs)")
        if jobs:
            s, body = get(f"{base}/api/jobs/{jobs[0]['id']}/ranked", cookie or "ats_role=fde")
            rows = json.loads(body).get("rows", []) if s == 200 else []
            check("ranked list renders", s == 200 and bool(rows), f"({jobs[0]['id']}: {len(rows)} rows)")
    g = os.environ.get("ATS_GUEST_URL")
    if g:
        s, body = get(g)
        check("guest page", s == 200 and bool(body), f"({s})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
