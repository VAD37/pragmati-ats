#!/usr/bin/env python3
"""Shared-core proof. Checks shared-core.json against the code, prints the split, writes shared-core.report.json.

PRIMARY measure: capability units per axis (data room v2.0: "not raw LOC"). LOC per axis is a SECONDARY view.
Fails (exit 1) when: a unit path matches nothing; a capability evidence path is missing; a source file in scope
is covered by zero or several units; the capability total core share is outside 60-75%; a core-class file names
a client (carbon|silico); a core-class file imports adapters.
WARN only (TODO, until core is cleaned): tenant-id branching in core (tenant_mode ==, theme id comparisons).
Scope: core/, adapters/, tenants/, web/src/core, web/src/tenant, web/src/main.tsx, db/migrations.
Excluded: fixtures, deploy, tests, web/src/mock, web/src/test-setup.ts.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AXES = ["functional_modules", "core_workflows", "backend_ai_services", "api_contracts", "base_ui_components"]
CLASSES = ["core", "adapter", "config"]
SCAN_DIRS = ["core", "adapters", "tenants", "web/src/core", "web/src/tenant", "web/src/main.tsx", "db/migrations"]
EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".css", ".yaml", ".yml", ".sql", ".json"}
SKIP_PARTS = {"__pycache__", "node_modules", "dist", ".venv", ".pytest_cache", ".ruff_cache"}
CLIENT_RE = re.compile(r"carbon|silico", re.IGNORECASE)
ADAPTER_IMPORT_RE = re.compile(r"^\s*(from\s+adapters(\.|\s)|import\s+adapters\b)|from\s+['\"][^'\"]*/adapters/", re.MULTILINE)
BRANCH_RE = re.compile(r"tenant_mode\s*[!=]==?|\btheme\w*\s*[!=]==?\s*['\"]|\btenant\.(?:name|id)\s*[!=]==?|\btenant_?[iI]d\s*[!=]==?")
LOW, HIGH = 60.0, 75.0


def is_test(p: Path) -> bool:
    s = p.as_posix()
    return "/tests/" in s or re.search(r"\.(test|spec)\.(ts|tsx|js)$", s) is not None or p.name == "conftest.py"


def source_files() -> list[Path]:
    out = []
    for d in SCAN_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in ([base] if base.is_file() else base.rglob("*")):
            rel = p.relative_to(ROOT)
            if p.is_file() and p.suffix in EXTS and not (set(rel.parts) & SKIP_PARTS) and not is_test(rel):
                out.append(rel)
    return sorted(out)


def expand(pattern: str) -> list[Path]:
    if (ROOT / pattern).is_file():
        return [Path(pattern)]
    if (ROOT / pattern).is_dir():
        pattern = pattern.rstrip("/") + "/**/*"
    elif pattern.endswith("/**"):
        pattern += "/*"
    return sorted(p.relative_to(ROOT) for p in ROOT.glob(pattern) if p.is_file())


def loc(rel: Path) -> int:
    return sum(1 for ln in (ROOT / rel).read_text(errors="replace").splitlines() if ln.strip())


def main() -> int:
    manifest = json.loads((ROOT / "shared-core.json").read_text())
    units = manifest["units"] if isinstance(manifest, dict) else manifest
    capabilities = manifest.get("capabilities", []) if isinstance(manifest, dict) else []
    errors: list[str] = []
    warns: list[str] = []
    files = set(source_files())
    owner: dict[Path, list[int]] = {}
    unit_loc = [0] * len(units)
    per: dict[str, dict[str, int]] = {a: {c: 0 for c in CLASSES} for a in AXES}

    for i, u in enumerate(units):
        if u.get("axis") not in AXES:
            errors.append(f"unit {u.get('path')}: bad axis {u.get('axis')!r}")
            continue
        if u.get("class") not in CLASSES:
            errors.append(f"unit {u.get('path')}: bad class {u.get('class')!r}")
            continue
        matched = expand(u["path"])
        if not matched:
            errors.append(f"unit path matches nothing: {u['path']}")
        for p in matched:
            owner.setdefault(p, []).append(i)

    for p in sorted(files):
        o = owner.get(p, [])
        if not o:
            errors.append(f"uncovered: {p}")
        elif len(o) > 1:
            errors.append(f"covered by {len(o)} units: {p} ({[units[j]['path'] for j in o]})")
        else:
            u = units[o[0]]
            n = loc(p)
            unit_loc[o[0]] += n
            if u.get("axis") in AXES and u.get("class") in CLASSES:
                per[u["axis"]][u["class"]] += n
            if u["class"] == "core":
                text = (ROOT / p).read_text(errors="replace")
                if CLIENT_RE.search(text):
                    errors.append(f"client name in core file: {p}")
                if ADAPTER_IMPORT_RE.search(text):
                    errors.append(f"core imports adapters: {p}")
                for ln, line in enumerate(text.splitlines(), 1):
                    if BRANCH_RE.search(line):
                        warns.append(f"TODO tenant-id branching in core: {p}:{ln}: {line.strip()[:80]}")

    def pct(a: float, b: float) -> float:
        return round(100 * a / b, 1) if b else 0.0

    # capabilities: primary measure
    cap_ids = set()
    for c in capabilities:
        if c.get("id") in cap_ids:
            errors.append(f"duplicate capability id {c.get('id')}")
        cap_ids.add(c.get("id"))
        if c.get("axis") not in AXES or c.get("class") not in CLASSES:
            errors.append(f"capability {c.get('id')}: bad axis/class")
        if not c.get("evidence"):
            errors.append(f"capability {c.get('id')}: no evidence paths")
        for ev in c.get("evidence", []):
            if not (ROOT / ev).exists():
                errors.append(f"capability {c.get('id')}: evidence path missing: {ev}")
    if not capabilities:
        errors.append("no capabilities in shared-core.json")

    axes_out = []
    for a in AXES:
        cs = [c for c in capabilities if c.get("axis") == a]
        n = len(cs)
        row = {"axis": a, "capabilities": n}
        for k in CLASSES:
            row[f"{k}_pct"] = pct(sum(1 for c in cs if c.get("class") == k), n)
        for t in ("carbon", "silico"):
            row[f"{t}_pct"] = pct(sum(1 for c in cs if c.get("tenant") == t), n)
        axes_out.append(row)
    n_all = len(capabilities)
    tot_pct = {k: pct(sum(1 for c in capabilities if c.get("class") == k), n_all) for k in CLASSES}
    total_core = tot_pct["core"]
    in_range = LOW <= total_core <= HIGH
    if not in_range:
        errors.append(f"capability total core {total_core}% outside {LOW:.0f}-{HIGH:.0f}%")

    # LOC: secondary view
    loc_axes = []
    tot = {c: 0 for c in CLASSES}
    for a in AXES:
        s_ = sum(per[a].values())
        for c in CLASSES:
            tot[c] += per[a][c]
        loc_axes.append({"axis": a, "loc": s_, **{f"{c}_pct": pct(per[a][c], s_) for c in CLASSES}})
    total = sum(tot.values())
    loc_view = {
        "note": "secondary view; core is large because it is built once, adapters are thin mocks",
        "axes": loc_axes,
        "total_loc": total,
        **{f"total_{c}_pct": pct(tot[c], total) for c in CLASSES},
    }

    report = {
        "method": "capability",
        "axes": axes_out,
        "total_capabilities": n_all,
        "total_core_pct": total_core,
        "total_adapter_pct": tot_pct["adapter"],
        "total_config_pct": tot_pct["config"],
        "total_carbon_pct": pct(sum(1 for c in capabilities if c.get("tenant") == "carbon"), n_all),
        "total_silico_pct": pct(sum(1 for c in capabilities if c.get("tenant") == "silico"), n_all),
        "loc_view": loc_view,
        "capabilities": capabilities,
        "units": [
            {"path": u["path"], "axis": u.get("axis"), "class": u.get("class"), "note": u.get("note", ""), "loc": unit_loc[i]}
            for i, u in enumerate(units)
        ],
        "warnings": warns,
        "target": {"low": LOW, "high": HIGH, "in_range": in_range},
    }
    (ROOT / "shared-core.report.json").write_text(json.dumps(report, indent=2) + "\n")

    print("PRIMARY: capability units")
    print(f"{'axis':<22}{'n':>5}{'core%':>8}{'adapter%':>10}{'config%':>9}{'carbon%':>9}{'silico%':>9}")
    for r in axes_out:
        print(f"{r['axis']:<22}{r['capabilities']:>5}{r['core_pct']:>8}{r['adapter_pct']:>10}{r['config_pct']:>9}{r['carbon_pct']:>9}{r['silico_pct']:>9}")
    print(f"{'TOTAL':<22}{n_all:>5}{total_core:>8}{report['total_adapter_pct']:>10}{report['total_config_pct']:>9}{report['total_carbon_pct']:>9}{report['total_silico_pct']:>9}")
    print("SECONDARY: LOC")
    for r in loc_axes:
        print(f"{r['axis']:<22}{r['loc']:>7}{r['core_pct']:>8}{r['adapter_pct']:>10}{r['config_pct']:>9}")
    print(f"{'TOTAL':<22}{total:>7}{loc_view['total_core_pct']:>8}{loc_view['total_adapter_pct']:>10}{loc_view['total_config_pct']:>9}")
    for w in warns:
        print("WARN:", w)
    for e in errors:
        print("FAIL:", e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
