"""JD-aware assessment (E2 in reports/silver-benchmark.md): per (CV, job) the model returns a verdict met|partial|not_found with
line ids for each criterion, plus relevant years with role line ids. Code validates the ids, copies the quotes and scores.
The model never returns a score, band, bucket or rank."""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from ..run_budget import RunLimit
from . import rules
from .extract import (
    FAULT_REASON,
    MIN_CONFIDENCE,
    AINotAllowed,
    AIQuota,
    AIRefusal,
    AITimeout,
    Extraction,
    Fact,
    NoAutomatedAI,
    PipelineCtx,
    prompt_doc,
)
from .guard import scan_lines, screening_revision
from .mask import MaskedDoc
from .parse import Line

if TYPE_CHECKING:
    from .score import Criteria

PROMPT_VERSION = "assess_v1"  # the default; a tenant selects assess_v2 (adds `fit`) with ai.prompt, and PipelineCtx.prompt carries it
PROMPT_PATH = Path(__file__).parent / "prompts" / "assess_v1.md"
PROMPT_VERSIONS = ("assess_v1", "assess_v2")
FIT_REASON_MAX = 160
FIT_NO_EVIDENCE_CAP = 50
UNASSESSED = ("low_confidence", "refusal")  # fallbacks caused by the CV itself, not by the AI being unavailable (score.AI_UNASSESSED)
_VERDICT_WORDS = re.compile(r"(?i)\b(hire|hired|hiring|reject\w*|recommend\w*|shortlist\w*|not suitable|unsuitable|should be|must be|do not|don't)\b")


def prompt_path(version: str) -> Path:
    return Path(__file__).parent / "prompts" / f"{version if version in PROMPT_VERSIONS else PROMPT_VERSION}.md"
VERDICTS = ("met", "partial", "not_found")
FAMS = list(rules.FAMILIES)
MAX_YEARS = 60.0

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["cv_role_family", "relevant_years", "years_line_ids", "confidence", "items"],
    "properties": {
        "cv_role_family": {"type": "string", "enum": FAMS},
        "relevant_years": {"type": "number"},
        "years_line_ids": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number"},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["id", "verdict", "line_ids"],
            "properties": {"id": {"type": "string"}, "verdict": {"type": "string", "enum": list(VERDICTS)},
                           "line_ids": {"type": "array", "items": {"type": "string"}}}}},
    },
}


SCHEMA_V2 = {**SCHEMA, "required": [*SCHEMA["required"], "fit", "fit_reason", "fit_line_ids"],
             "properties": {**SCHEMA["properties"], "fit": {"type": "integer"}, "fit_reason": {"type": "string"},
                            "fit_line_ids": {"type": "array", "items": {"type": "string"}}}}


def schema_for(version: str) -> dict:
    return SCHEMA_V2 if version == "assess_v2" else SCHEMA


@dataclass
class Assessment(Extraction):
    """Extraction plus the verdicts. `items is None` marks a row stored before assess_v1 (scored from keyword rules)."""
    items: list[dict] | None = None  # [{id, verdict, line_ids}] for m1.. (must-have), s1.. (skill), n1.. (nice)
    relevant_years: float = 0.0
    years_line_ids: list[str] = field(default_factory=list)
    fit: int | None = None  # assess_v2: the model's holistic 0-100 judgement; code never recomputes it (score.py only caps it)
    fit_reason: str = ""
    fit_line_ids: list[str] = field(default_factory=list)
    cache_key: str | None = field(default=None, repr=False, compare=False)


def crit_items(c: Criteria) -> list[tuple[str, str, str]]:
    """(id, kind, text) in a stable order: m = must-have, n = nice-to-have, s = skill."""
    out = [(f"m{i}", "must_have", m.get("text", "")) for i, m in enumerate(c.must_haves, 1)]
    out += [(f"n{i}", "nice", m.get("text", "")) for i, m in enumerate(c.nice_to_haves, 1)]
    out += [(f"s{i}", "skill", s) for i, s in enumerate(c.skills, 1)]
    return out


def criteria_hash(c: Criteria) -> str:
    return hashlib.sha256(json.dumps([c.title, c.role_family, c.required_years, crit_items(c)], sort_keys=True).encode()).hexdigest()[:16]


def assess_key(masked: MaskedDoc, crit: Criteria, model: str, prompt: str = PROMPT_VERSION) -> str:
    """sha256(masked text + criteria hash + prompt version + model). Weights are not in it: re-weighting never calls the AI."""
    text = "\n".join(f"{ln.id}\t{ln.text}" for ln in masked.lines)
    key = f"{text}|{criteria_hash(crit)}|{prompt}|{model}" + screening_revision(masked.lines)
    return hashlib.sha256(key.encode()).hexdigest()


# Recorded fixture files predate request fingerprints. Their replies apply only to
# these prompt/schema digests and the options used by the fixture recorder.
_FIXTURE_PROMPTS = {
    "assess_v1": ("7da11c87fd75c28a08227ab4365004b37145a50a48d3c9c5be6d8022a5d06dba",
                  "96a4c6e2a315eb9866c74fc431546824c430059284336659a9129056116248c5"),
    "assess_v2": ("aeac022334c1b92120a8251945b80655f6fc9cec4ab41aef6fc411b55541e3d2",
                  "6d5bb4f4dc250b8c3e77ece4047ec615d6b8367fdf6bad98c165f868c94897b0"),
}


def fingerprint(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def assessment_keys(masked: MaskedDoc, sent: MaskedDoc, crit: Criteria, ctx: PipelineCtx) -> tuple[str, ...]:
    if ctx.cache_scope is None:  # in-memory benchmarks and the standalone fixture recorder
        return (assess_key(masked, crit, ctx.model, ctx.prompt),)
    system = hashlib.sha256(prompt_path(ctx.prompt).read_text(encoding="utf-8").encode()).hexdigest()
    schema = hashlib.sha256(json.dumps(schema_for(ctx.prompt), sort_keys=True).encode()).hexdigest()
    tenant, operation, provider = ctx.cache_scope
    keywords = [crit.must_haves, crit.nice_to_haves] if provider == "mock" else None
    key = fingerprint("assessment-v1", ctx.cache_scope, ctx.model, ctx.prompt, system, schema, ctx.effort,
                      ctx.max_tokens, render_user(sent, crit), keywords)
    fixture_profile = ("claude-sonnet-5-5", "assess_v2") if operation == "second" else ("claude-haiku-5-5", ctx.prompt)
    if ((ctx.model, ctx.prompt) == fixture_profile and ctx.max_tokens > 0 and ctx.effort == "low"
            and (system, schema) == _FIXTURE_PROMPTS.get(ctx.prompt)):
        # A completed recorded reply fits a changed token ceiling when its recorded
        # output fits. Incomplete replies have no usage and require the original cap.
        legacy = assess_key(masked, crit, ctx.model, ctx.prompt)
        return key, f"fixture:{tenant}:{legacy}"
    return (key,)


def cached_assessment(value: dict | None, key: str, ctx: PipelineCtx) -> bool:
    if not value:
        return False
    if key.startswith("fixture:"):
        if value.get("items") is not None:
            return 0 < int(value.get("tokens_out", 0)) <= ctx.max_tokens
        original_cap = 8000 if ctx.cache_scope[1] == "second" else 3000
        return value.get("unassessed") in UNASSESSED and ctx.max_tokens == original_cap
    return value.get("items") is not None or value.get("unassessed") in UNASSESSED


def render_user(sent: MaskedDoc, c: Criteria) -> str:
    from .extract import render_data

    rows = "\n".join(f"{i}\t[{k}]\t{t}" for i, k, t in crit_items(c))
    head = f"<job>\ntitle: {c.title}\nrole_family: {c.role_family}\nrequired_years: {c.required_years:g}\n</job>\n<criteria>\n{rows}\n</criteria>\n"
    return head + render_data(sent)


# ---- rules: the same JSON shape without a model (MockAI, the fallback, and rows stored before assess_v1)
def match_term(term: str, lines: list[Line]) -> list[Line]:
    pats = []
    for alias in term.split("|"):
        if alias.strip():
            pats += rules.term_patterns(alias)
    return [ln for ln in lines if any(p.search(ln.text) for p in pats)]


def eval_keywords(item: dict | str, lines: list[Line]) -> tuple[str, list[Line]]:
    """Keywords are all required (each may be 'a|b' aliases). met = all, partial = some, not_found = none."""
    kws = item if isinstance(item, list) else item.get("keywords") or [item.get("text", "")]
    hit: list[Line] = []
    n_hit = 0
    for kw in kws:
        got = match_term(kw, lines)
        if got:
            n_hit += 1
            hit += got[:2]
    verdict = "met" if n_hit == len(kws) else "partial" if n_hit else "not_found"
    return verdict, list({ln.id: ln for ln in hit}.values())


def usable_lines(lines: list[Line]) -> list[Line]:
    bad = {f.line_id for f in scan_lines(lines)}
    return [ln for ln in lines if not ln.zone and ln.id not in bad]


def rules_data(lines: list[Line], crit: Criteria) -> dict:
    """Keyword verdicts and role-family years from the dictionary rules (what E0 scored)."""
    text_lines = usable_lines(lines)
    facts, fam, _ = rules.extract_rules(text_lines, crit.role_family)
    items = []
    for i, m in enumerate(crit.must_haves, 1):
        v, got = eval_keywords(m, text_lines)
        items.append({"id": f"m{i}", "verdict": v, "line_ids": [x.id for x in got]})
    for i, m in enumerate(crit.nice_to_haves, 1):
        v, got = eval_keywords(m, text_lines)
        items.append({"id": f"n{i}", "verdict": v, "line_ids": [x.id for x in got]})
    for i, s in enumerate(crit.skills, 1):
        got = match_term(s, text_lines)[:2]
        items.append({"id": f"s{i}", "verdict": "met" if got else "not_found", "line_ids": [x.id for x in got]})
    roles = [f for f in facts if f["kind"] == "role" and rules.families_match(f["value"].get("family", "other"), crit.role_family)]
    return {"cv_role_family": fam, "relevant_years": rules.union_years(roles), "years_line_ids": [f["line_ids"][0] for f in roles],
            "confidence": 0.6 if facts else 0.0, "items": items}


def _facts(masked: MaskedDoc) -> list[Fact]:
    facts, _, _ = rules.extract_rules(usable_lines(masked.lines))
    return [Fact(f["kind"], f["value"], f["line_ids"]) for f in facts]


def _build(masked: MaskedDoc, d: dict, screened_by: str, model: str | None, t0: float, hit: bool = False, reason: str | None = None,
           usage: dict | None = None, prompt: str = PROMPT_VERSION) -> Assessment:
    facts = _facts(masked)
    roles = [{"value": f.value} for f in facts if f.kind == "role"]
    u = usage or {}
    return Assessment(
        facts=facts, role_family=d["cv_role_family"], total_years=rules.union_years(roles), screened_by=screened_by,
        confidence=d["confidence"], model=model, prompt_version=prompt,
        tokens_in=0 if hit else int(u.get("tokens_in", 0)), tokens_out=0 if hit else int(u.get("tokens_out", 0)),
        cost_usd=0.0 if hit else float(u.get("cost_usd", 0.0)), cache_hit=hit, latency_ms=int((time.monotonic() - t0) * 1000),
        fallback_reason=reason, items=d["items"], relevant_years=d["relevant_years"], years_line_ids=d["years_line_ids"],
        fit=d.get("fit"), fit_reason=d.get("fit_reason") or "", fit_line_ids=list(d.get("fit_line_ids") or []))


def _rules_only(masked: MaskedDoc, crit: Criteria, reason: str | None, t0: float, usage: dict | None = None,
                model: str | None = None, *, hit: bool = False, prompt: str = PROMPT_VERSION) -> Assessment:
    """Keyword result. If the provider billed a reply we could not use (low confidence, partial, refusal), its tokens and cost are kept."""
    billed = bool(usage) and float(usage.get("cost_usd", 0.0)) > 0
    return _build(masked, rules_data(masked.lines, crit), "rules_only", model if billed else None, t0, hit=hit, reason=reason, usage=usage if billed else None, prompt=prompt)


def _validate(raw, ids: set[str], crit: Criteria) -> dict | None:
    """None for a garbled reply (the caller falls back to keyword rules; an upload never crashes on a bad reply).
    Drops line ids that are not in the CV; a met/partial verdict without a valid id becomes not_found; numbers must be finite."""
    try:
        return _validate_checked(raw, ids, crit)
    except Exception:  # noqa: BLE001  any shape we did not expect is a bad reply
        return None


def _validate_checked(raw, ids: set[str], crit: Criteria) -> dict | None:
    if not isinstance(raw, dict) or raw.get("_partial") or not isinstance(raw.get("items"), list):
        return None
    got = {}
    for it in raw["items"]:
        if isinstance(it, dict) and isinstance(it.get("id"), str):
            lids = [i for i in (it.get("line_ids") or []) if isinstance(i, str) and i in ids]
            v = it.get("verdict")
            ok = isinstance(v, str) and v in ("met", "partial") and bool(lids)
            got[it["id"]] = (v if ok else "not_found", lids if ok else [])
    items = [{"id": i, "verdict": got.get(i, ("not_found", []))[0], "line_ids": got.get(i, ("not_found", []))[1]}
             for i, _, _ in crit_items(crit)]
    ylids = [i for i in (raw.get("years_line_ids") or []) if isinstance(i, str) and i in ids]
    try:
        yrs = float(raw.get("relevant_years") or 0)
        yrs = min(MAX_YEARS, max(0.0, yrs)) if math.isfinite(yrs) else 0.0
    except (TypeError, ValueError):
        yrs = 0.0
    try:
        conf = float(raw.get("confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    if isinstance(raw.get("confidence"), bool) or not math.isfinite(conf):
        return None  # NaN / inf / true: not a usable confidence -> low_confidence fallback
    conf = min(1.0, max(0.0, conf))
    fam = raw.get("cv_role_family") or raw.get("role_family")
    out = {"cv_role_family": rules.norm_family(fam), "relevant_years": yrs if ylids else 0.0, "years_line_ids": ylids,
           "confidence": conf, "items": items}
    out.update(_validate_fit(raw, ids))
    return out


def _validate_fit(raw: dict, ids: set[str]) -> dict:
    """assess_v2 `fit`: integer 0-100 (clamped), reason one line <= 160 chars with no verdict words, 1-3 line ids that exist in the CV.
    A fit with no valid line id is capped at 50. A reply without a usable fit (v1, or garbled) has fit None: the checklist scores it."""
    f = raw.get("fit")
    if isinstance(f, bool) or not isinstance(f, (int, float)) or not math.isfinite(f):
        return {"fit": None, "fit_reason": "", "fit_line_ids": []}
    fit = min(100, max(0, round(f)))
    lids = list(dict.fromkeys(i for i in (raw.get("fit_line_ids") or []) if isinstance(i, str) and i in ids))[:3]
    if not lids:
        fit = min(fit, FIT_NO_EVIDENCE_CAP)
    reason = " ".join(str(raw.get("fit_reason") or "").split())
    if _VERDICT_WORDS.search(reason):
        reason = ""
    if len(reason) > FIT_REASON_MAX:
        reason = reason[:FIT_REASON_MAX - 1].rstrip() + "…"
    return {"fit": fit, "fit_reason": reason, "fit_line_ids": lids}


def assess(masked: MaskedDoc, crit: Criteria, ctx: PipelineCtx) -> Assessment:
    t0 = time.monotonic()
    if masked.needs_ocr or not any(ln.text.strip() for ln in masked.lines):
        return Assessment([], "other", 0.0, "needs_person", 0.0, None, PROMPT_VERSION, fallback_reason="no_text", items=[])
    if not ctx.ai_enabled or ctx.ai is None:
        return _rules_only(masked, crit, "ai_off", t0)
    if ctx.fault in ("ai_timeout", "low_confidence"):
        return _rules_only(masked, crit, FAULT_REASON[ctx.fault], t0)
    sent = prompt_doc(masked)
    keys = assessment_keys(masked, sent, crit, ctx)

    def replay() -> Assessment | None:
        for key in keys:
            cached = ctx.cache.get(key)
            if cached_assessment(cached, key, ctx):
                if cached.get("items") is not None:
                    result = _build(masked, cached, "ai", cached.get("model"), t0, hit=True, prompt=ctx.prompt)
                else:
                    result = _rules_only(masked, crit, cached["unassessed"], t0, hit=True, prompt=ctx.prompt)
                result.cache_key = key
                return result
        return None

    if (hit := replay()) is not None:
        return hit
    if ctx.fault in FAULT_REASON:
        return _rules_only(masked, crit, FAULT_REASON[ctx.fault], t0)
    if isinstance(ctx.ai, NoAutomatedAI):
        return _rules_only(masked, crit, "ai_off", t0)

    claim = getattr(ctx.cache, "claim", None)
    with claim(keys[0]) if claim is not None else nullcontext():
        if claim is not None and (hit := replay()) is not None:
            return hit
        result = _assess_miss(masked, sent, crit, ctx, keys[0], t0)
        if result.screened_by == "ai" or result.fallback_reason in UNASSESSED:
            result.cache_key = keys[0]
        return result


def _assess_miss(masked: MaskedDoc, sent: MaskedDoc, crit: Criteria, ctx: PipelineCtx, key: str, t0: float) -> Assessment:
    pv = ctx.prompt
    try:
        raw = ctx.ai.assess(sent, crit, pv)
    except RunLimit:
        return _rules_only(masked, crit, "budget", t0)
    except AINotAllowed:
        return _rules_only(masked, crit, "ai_off", t0)
    except AITimeout as e:
        return _rules_only(masked, crit, "ai_timeout", t0, getattr(e, "usage", None), ctx.model)
    except AIQuota:
        return _rules_only(masked, crit, "ai_quota", t0)
    except AIRefusal as e:  # the model read this CV and refused: score.py caps the keyword score and flags the row
        ctx.cache.put(key, {"unassessed": "refusal"})
        return _rules_only(masked, crit, "refusal", t0, getattr(e, "usage", None), ctx.model, prompt=pv)
    except Exception as e:  # noqa: BLE001  AIError or anything the adapter leaks
        return _rules_only(masked, crit, "ai_error", t0, getattr(e, "usage", None), ctx.model)
    u = raw.get("usage", {}) if isinstance(raw, dict) else {}
    d = _validate(raw, {ln.id for ln in sent.lines}, crit)
    if d is None or d["confidence"] < MIN_CONFIDENCE:
        ctx.cache.put(key, {"unassessed": "low_confidence"})
        return _rules_only(masked, crit, "low_confidence", t0, u, ctx.model, prompt=pv)
    ctx.cache.put(key, {**d, "model": ctx.model, "tokens_in": int(u.get("tokens_in", 0)), "tokens_out": int(u.get("tokens_out", 0)),
                        "cost_usd": float(u.get("cost_usd", 0.0))})
    return _build(masked, d, "ai", ctx.model, t0, usage=u, prompt=pv)
