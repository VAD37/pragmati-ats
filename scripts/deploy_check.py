#!/usr/bin/env python3
"""Post-deploy check. Polls /deploy-version on both hosts until it shows the commit, then checks /api/health.

Usage: deploy_check.py [commit] [--timeout-min 20]   (commit defaults to GITHUB_SHA or git HEAD)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

HOSTS = ["https://ats-carbon.vad37.com", "https://ats-silico.vad37.com"]


def get(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "ats-deploy-check", "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode(errors="replace").strip()
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001
        return 0, str(e)


def main(argv: list[str]) -> int:
    timeout_min = 20.0
    if "--timeout-min" in argv:
        i = argv.index("--timeout-min")
        timeout_min = float(argv[i + 1])
        del argv[i : i + 2]
    commit = argv[1] if len(argv) > 1 else os.environ.get("GITHUB_SHA") or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    deadline = time.time() + timeout_min * 60
    pending = set(HOSTS)
    while pending and time.time() < deadline:
        for h in sorted(pending):
            code, body = get(f"{h}/deploy-version")
            if code == 200 and body == commit:
                print(f"ok version {h} {commit[:8]}")
                pending.discard(h)
            else:
                print(f"wait {h} code={code} got={body[:12]!r} want={commit[:8]}", flush=True)
        if pending:
            time.sleep(30)
    if pending:
        print(f"FAIL timeout: {sorted(pending)} never showed {commit[:8]}", file=sys.stderr)
        return 1
    # The proxy serves the new commit before the API finishes booting (migrations),
    # so poll health until the same deadline instead of checking once.
    sick = set(HOSTS)
    while sick and time.time() < deadline:
        for h in sorted(sick):
            code, payload = get(f"{h}/api/health")
            print(f"health {h} {code}", flush=True)
            try:
                health = json.loads(payload)
            except ValueError:
                continue
            if code == 200 and isinstance(health, dict) and health.get("ok") and health.get("commit") == commit:
                sick.discard(h)
        if sick:
            time.sleep(10)
    if sick:
        print(f"FAIL health: {sorted(sick)} not 200 before timeout", file=sys.stderr)
    return 1 if sick else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
