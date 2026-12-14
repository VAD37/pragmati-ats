#!/usr/bin/env python3
"""Shared-core proof. Checks shared-core.json against the code, prints the split, writes shared-core.report.json.

Fails (exit 1) when: a manifest path matches nothing; a source file under core/, adapters/, tenants/, web/src/
is covered by zero or several units; total core share is outside 60-75%; a core-class file names a client
(carbon|silico); a core-class file imports adapters.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AXES = ["functional_modules", "core_workflows", "backend_ai_services", "api_contracts", "base_ui_components"]
CLASSES = ["core", "adapter", "config"]
SCAN_DIRS = ["core", "adapters", "tenants", "web/src"]
EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".css", ".yaml", ".yml", ".sql", ".json"}
SKIP_PARTS = {"__pycache__", "node_modules", "dist", ".venv", ".pytest_cache", ".ruff_cache"}
CLIENT_RE = re.compile(r"carbon|silico", re.IGNORECASE)
ADAPTER_IMPORT_RE = re.compile(r"^\s*(from\s+adapters(\.|\s)|import\s+adapters\b)|from\s+['\"][^'\"]*/adapters/", re.MULTILINE)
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
        for p in base.rglob("*"):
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
    errors: list[str] = []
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

    def pct(a: int, b: int) -> float:
        return round(100 * a / b, 1) if b else 0.0

    axes_out = []
    tot = {c: 0 for c in CLASSES}
    for a in AXES:
        s = sum(per[a].values())
        for c in CLASSES:
            tot[c] += per[a][c]
        axes_out.append({"axis": a, "loc": s, **{f"{c}_pct": pct(per[a][c], s) for c in CLASSES}})
    total = sum(tot.values())
    total_core = pct(tot["core"], total)
    if not (LOW <= total_core <= HIGH):
        errors.append(f"total core {total_core}% outside {LOW:.0f}-{HIGH:.0f}%")

    report = {
        "axes": axes_out,
        "total_loc": total,
        "total_core_pct": total_core,
        "total_adapter_pct": pct(tot["adapter"], total),
        "total_config_pct": pct(tot["config"], total),
        "units": [
            {"path": u["path"], "axis": u.get("axis"), "class": u.get("class"), "note": u.get("note", ""), "loc": unit_loc[i]}
            for i, u in enumerate(units)
        ],
    }
    (ROOT / "shared-core.report.json").write_text(json.dumps(report, indent=2) + "\n")

    print(f"{'axis':<22}{'loc':>7}{'core%':>8}{'adapter%':>10}{'config%':>9}")
    for r in axes_out:
        print(f"{r['axis']:<22}{r['loc']:>7}{r['core_pct']:>8}{r['adapter_pct']:>10}{r['config_pct']:>9}")
    print(f"{'TOTAL':<22}{total:>7}{total_core:>8}{report['total_adapter_pct']:>10}{report['total_config_pct']:>9}")
    for e in errors:
        print("FAIL:", e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
