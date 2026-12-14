"""Deterministic scorer. Same facts + criteria in, same score out. Quotes are copied from lines by id."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import rules
from .assess import Assessment, rules_data, usable_lines
from .parse import Line

RULE_VERSION = "rules-2026.12.2"
DEFAULT_WEIGHTS = {"must_haves": 50, "years": 20, "skills": 20, "nice": 10}
WRONG_CAP, JUNIOR_CAP = 29, 69
FLOOR = 30  # scoring.md anchors: in-family scores are never below 30 (bad_fit 30-54, junior 30-69); only wrong_placement may go lower
NEEDS_PERSON_REASON = "Needs OCR or human read"


@dataclass
class Criteria:
    title: str
    role_family: str
    required_years: float
    must_haves: list[dict] = field(default_factory=list)  # {id, text, keywords: [..]}; "a|b" = aliases
    skills: list[str] = field(default_factory=list)
    nice_to_haves: list[dict] = field(default_factory=list)


@dataclass
class Score:
    score: int
    band: str
    bucket: str
    reason: str
    rule_version: str
    parts: list[dict]
    must_haves: list[dict]
    screened_by: str


def band_of(score: int) -> str:
    return "A" if score >= 80 else "B" if score >= 55 else "C" if score >= 30 else "D"


def _round(x: float) -> int:
    return math.floor(x + 0.5)


def _weights(w: dict | None) -> dict:
    w = {**DEFAULT_WEIGHTS, **(w or {})}
    tot = sum(max(0, v) for v in w.values()) or 1
    return {k: max(0, v) * 100 / tot for k, v in w.items()}


def _evidence(lns: list[Line], cap: int = 4) -> list[dict]:
    return [{"line_id": ln.id, "quote": ln.text} for ln in lns[:cap]]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s.islower() else s


def score(a: Assessment, crit: Criteria, lines: list[Line], weights: dict | None = None) -> Score:
    """Verdicts and line ids come from the assessment; code checks the ids, copies the quotes and does the arithmetic."""
    if a.screened_by == "needs_person":
        return Score(0, "D", "manual_review", NEEDS_PERSON_REASON, RULE_VERSION, [], [], "needs_person")
    w = _weights(weights)
    byid = {ln.id: ln for ln in usable_lines(lines)}
    items, rel_years, yr_ids = a.items, a.relevant_years, a.years_line_ids
    if items is None:  # a row stored before assess_v1: keyword rules on the stored lines
        d = rules_data(lines, crit)
        items, rel_years, yr_ids = d["items"], d["relevant_years"], d["years_line_ids"]
    ver = {}
    for it in items:
        ids = [i for i in it.get("line_ids", []) if i in byid]
        v = it.get("verdict")
        ver[it.get("id")] = (v if v in ("met", "partial") and ids else "not_found", ids)

    def unit(v):
        return 1.0 if v == "met" else 0.5 if v == "partial" else 0.0

    def group(prefix, n):
        res = [ver.get(f"{prefix}{i}", ("not_found", [])) for i in range(1, n + 1)]
        return res, sum(unit(v) for v, _ in res), [byid[i] for _, ids in res for i in ids[:2]]

    mh, mh_units, mh_lines = group("m", len(crit.must_haves))
    nh, nice_units, nice_lines = group("n", len(crit.nice_to_haves))
    sk, sk_units, sk_lines = group("s", len(crit.skills))
    mh_out = [{"id": it.get("id"), "text": it.get("text", ""), "verdict": v, "line_ids": ids} for it, (v, ids) in zip(crit.must_haves, mh)]
    mh_missing = [it.get("text", "") for it, (v, _) in zip(crit.must_haves, mh) if v != "met"]
    n_met = sum(1 for v, _ in mh if v == "met")
    nice_met = sum(1 for v, _ in nh if v == "met")
    sk_hit = sum(1 for v, _ in sk if v != "not_found")
    yr_lines = [byid[i] for i in yr_ids if i in byid]
    rel_years = max(0.0, float(rel_years or 0)) if yr_lines else 0.0
    req = crit.required_years

    spec = [
        ("must_haves", len(crit.must_haves), mh_units / max(1, len(crit.must_haves)), mh_lines,
         f"{n_met}/{len(crit.must_haves)} must-haves"),
        ("years", 1 if (req > 0 or rel_years) else 0, min(1.0, rel_years / req) if req > 0 else (1.0 if rel_years else 0.0),
         yr_lines, f"{rel_years:g} years ({req:g} asked)"),
        ("skills", len(crit.skills), sk_units / max(1, len(crit.skills)), sk_lines, f"{sk_hit}/{len(crit.skills)} skills"),
        ("nice", len(crit.nice_to_haves), nice_units / max(1, len(crit.nice_to_haves)), nice_lines,
         f"{nice_met}/{len(crit.nice_to_haves)} nice-to-haves"),
    ]
    active = {k: w[k] for k, n, *_ in spec if n}
    scale = 100 / (sum(active.values()) or 1)
    parts, total = [], 0.0
    for key, n, frac, lns, detail in spec:
        mx = _round(w[key] * scale) if n else 0
        pts = round(frac * w[key] * scale, 2) if (n and lns) else 0.0
        parts.append({"part": key, "points": pts, "max": mx, "evidence": _evidence(lns), "detail": detail})
        total += pts
    raw = _round(total)

    # buckets, precedence order
    cv_fam = rules.norm_family(a.role_family)
    if cv_fam != "other" and not rules.families_match(cv_fam, crit.role_family):
        final, bucket = min(raw, WRONG_CAP), "wrong_placement"
    elif req > 0 and rel_years < req / 2:
        final, bucket = max(FLOOR, min(raw, JUNIOR_CAP)), "junior"
    else:
        final = max(FLOOR, raw)
        bucket = "bad_fit" if final < 55 else "good" if final < 80 or n_met < len(crit.must_haves) else "best_fit"

    band = band_of(final)
    label = crit.skills[0] if crit.skills else crit.role_family
    bits = [f"{final}", band, f"{n_met}/{len(crit.must_haves)} must-haves"
            + (f" (no {', '.join(_cap(m[:40]) for m in mh_missing[:3])})" if mh_missing else ""),
            f"{rel_years:g} years {_cap(label)} ({req:g} asked)", f"{sk_hit}/{len(crit.skills)} skills",
            f"{nice_met}/{len(crit.nice_to_haves)} nice-to-haves"]
    return Score(final, band, bucket, " · ".join(bits), RULE_VERSION, parts, mh_out, a.screened_by)
