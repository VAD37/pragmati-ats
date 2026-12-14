"""Deterministic scorer. Same facts + criteria in, same score out. Quotes are copied from lines by id."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import rules
from .extract import Extraction
from .guard import scan_lines
from .parse import Line

RULE_VERSION = "rules-2026.12.1"
DEFAULT_WEIGHTS = {"must_haves": 50, "years": 20, "skills": 20, "nice": 10}
WRONG_CAP, JUNIOR_CAP = 29, 69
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


def _match_term(term: str, lines: list[Line]) -> list[Line]:
    pats = []
    for alias in term.split("|"):
        if alias.strip():
            pats += rules.term_patterns(alias)
    return [ln for ln in lines if any(p.search(ln.text) for p in pats)]


def _eval_item(item: dict | str, lines: list[Line]) -> tuple[str, list[Line], list[str]]:
    """Keywords are all required (each may be 'a|b' aliases). met = all, partial = some, not_found = none."""
    kws = item if isinstance(item, list) else item.get("keywords") or [item.get("text", "")]
    hit_lines: list[Line] = []
    missing: list[str] = []
    n_hit = 0
    for kw in kws:
        got = _match_term(kw, lines)
        if got:
            n_hit += 1
            hit_lines += got[:2]
        else:
            missing.append(kw.split("|")[0])
    verdict = "met" if n_hit == len(kws) else "partial" if n_hit else "not_found"
    uniq = list({ln.id: ln for ln in hit_lines}.values())
    return verdict, uniq, missing


def _evidence(lns: list[Line], cap: int = 4) -> list[dict]:
    return [{"line_id": ln.id, "quote": ln.text} for ln in lns[:cap]]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s.islower() else s


def score(ex: Extraction, crit: Criteria, lines: list[Line], weights: dict | None = None) -> Score:
    if ex.screened_by == "needs_person":
        return Score(0, "D", "manual_review", NEEDS_PERSON_REASON, RULE_VERSION, [], [], "needs_person")
    w = _weights(weights)
    injected = {f.line_id for f in scan_lines(lines)}
    text_lines = [ln for ln in lines if ln.id not in injected and not ln.zone]
    byid = {ln.id: ln for ln in lines}

    # must-haves
    mh_out, mh_units, mh_lines, mh_missing = [], 0.0, [], []
    for it in crit.must_haves:
        v, got, missing = _eval_item(it, text_lines)
        mh_out.append({"id": it.get("id"), "text": it.get("text", ""), "verdict": v, "line_ids": [x.id for x in got]})
        mh_units += 1.0 if v == "met" else 0.5 if v == "partial" else 0.0
        mh_lines += got
        if v != "met":
            mh_missing.append(missing[0] if missing else it.get("text", ""))
    n_met = sum(1 for m in mh_out if m["verdict"] == "met")

    # years: roles in the job's family
    rel_roles = [f for f in ex.facts if f.kind == "role" and rules.families_match(f.value.get("family", "other"), crit.role_family)]
    rel_years = rules.union_years([{"value": f.value} for f in rel_roles])
    yr_lines = [byid[i] for f in rel_roles for i in f.line_ids[:1] if i in byid]
    req = crit.required_years

    # skills
    sk_hit = [s for s in crit.skills if _match_term(s, text_lines)]
    sk_lines = [ln for s in sk_hit for ln in _match_term(s, text_lines)[:1]]

    # nice
    nice_units, nice_lines, nice_met = 0.0, [], 0
    for it in crit.nice_to_haves:
        v, got, _ = _eval_item(it, text_lines)
        nice_units += 1.0 if v == "met" else 0.5 if v == "partial" else 0.0
        nice_met += v == "met"
        nice_lines += got

    spec = [
        ("must_haves", len(crit.must_haves), mh_units / max(1, len(crit.must_haves)), mh_lines,
         f"{n_met}/{len(crit.must_haves)} must-haves"),
        ("years", 1 if (req > 0 or rel_years) else 0, min(1.0, rel_years / req) if req > 0 else (1.0 if rel_years else 0.0),
         yr_lines, f"{rel_years:g} years ({req:g} asked)"),
        ("skills", len(crit.skills), len(sk_hit) / max(1, len(crit.skills)), sk_lines,
         f"{len(sk_hit)}/{len(crit.skills)} skills"),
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
    cv_fam = rules.norm_family(ex.role_family)
    if cv_fam != "other" and not rules.families_match(cv_fam, crit.role_family):
        final, bucket = min(raw, WRONG_CAP), "wrong_placement"
    elif req > 0 and rel_years < req / 2:
        final, bucket = min(raw, JUNIOR_CAP), "junior"
    else:
        final = raw
        bucket = "bad_fit" if final < 55 else "good" if final < 80 or n_met < len(crit.must_haves) else "best_fit"

    band = band_of(final)
    label = crit.skills[0] if crit.skills else crit.role_family
    bits = [f"{final}", band, f"{n_met}/{len(crit.must_haves)} must-haves"
            + (f" (no {', '.join(_cap(m) for m in mh_missing[:3])})" if mh_missing else ""),
            f"{rel_years:g} years {_cap(label)} ({req:g} asked)", f"{len(sk_hit)}/{len(crit.skills)} skills",
            f"{nice_met}/{len(crit.nice_to_haves)} nice-to-haves"]
    return Score(final, band, bucket, " · ".join(bits), RULE_VERSION, parts, mh_out, ex.screened_by)
