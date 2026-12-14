#!/usr/bin/env python3
"""Architect's cold LOC recount (second view; the primary count is the capability-unit table in arch-*.md).
Reads committed files at a git ref, not the working tree. Usage: python docs/reviews/arch-recount.py [REF]
Exclusions: tests, test setup, web/src/mock (dev double), empty __init__.py. db/ counts as core."""
import collections
import re
import subprocess
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[2]
REF = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
AXES = ["functional_modules", "core_workflows", "backend_ai_services", "api_contracts", "base_ui_components"]


def git(*a):
    return subprocess.run(["git", "-C", str(R), *a], capture_output=True, text=True, errors="replace").stdout


def loc(f):
    return sum(1 for ln in git("show", f"{REF}:{f}").splitlines() if ln.strip())


def cls(f):
    if re.search(r"(/tests/|\.test\.|conftest|test-setup)", f) or f.startswith("web/src/mock/"):
        return None
    if f.endswith("__init__.py") and loc(f) == 0:
        return None
    if f.startswith("adapters/"):
        return ("functional_modules", "adapter")
    if f.startswith("tenants/"):
        return ("functional_modules", "config")
    if f.startswith("web/src/tenant/"):
        return ("base_ui_components", "config")
    if f.startswith("db/"):
        return ("functional_modules", "core")
    if f.startswith(("core/ats_core/pipeline/", "core/ats_core/telemetry/")):
        return ("backend_ai_services", "core")
    m = {"cache.py": "backend_ai_services", "metrics.py": "backend_ai_services", "db.py": "backend_ai_services",
         "export.py": "backend_ai_services", "engine.py": "core_workflows", "guest.py": "core_workflows",
         "ranking.py": "core_workflows", "locks.py": "core_workflows", "reset.py": "core_workflows",
         "outbox.py": "core_workflows", "app.py": "api_contracts", "serial.py": "api_contracts", "views.py": "api_contracts",
         "config.py": "functional_modules", "ports.py": "functional_modules"}
    b = f.rsplit("/", 1)[-1]
    if f.startswith("core/ats_core/") and b in m:
        return (m[b], "core")
    if f in ("web/src/core/api.ts", "web/src/core/types.ts"):
        return ("api_contracts", "core")
    if f.startswith("web/src/core/screens/"):
        return ("core_workflows", "core")
    if f.startswith("web/src/"):
        return ("base_ui_components", "core")
    return ("UNCLASSIFIED", "core")


agg = collections.defaultdict(collections.Counter)
for f in git("ls-tree", "-r", "--name-only", REF, "core", "adapters", "tenants", "web/src", "db").split():
    c = cls(f)
    if c:
        agg[c[0]][c[1]] += loc(f)
tot = collections.Counter()
print(f"ref {git('rev-parse', '--short', REF).strip()}")
for a in [*AXES, "UNCLASSIFIED"]:
    if a in agg:
        s = sum(agg[a].values())
        tot.update(agg[a])
        print(f"{a:22}{s:6}  core {100*agg[a]['core']/s:5.1f}  adapter {100*agg[a]['adapter']/s:5.1f}  config {100*agg[a]['config']/s:5.1f}")
s = sum(tot.values())
print(f"{'TOTAL':22}{s:6}  core {100*tot['core']/s:5.1f}  adapter {100*tot['adapter']/s:5.1f}  config {100*tot['config']/s:5.1f}")
