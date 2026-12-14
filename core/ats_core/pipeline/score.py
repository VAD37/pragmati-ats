"""Deterministic scorer. Same facts + criteria in, same score out. Quotes are copied from lines by id."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import rules
from .assess import FIT_NO_EVIDENCE_CAP, UNASSESSED, Assessment, rules_data, usable_lines
from .calibration import calibrated
from .parse import Line

RULE_VERSION = "rules-2026.12.4"
DEFAULT_WEIGHTS = {"must_haves": 50, "years": 20, "skills": 20, "nice": 10}
WRONG_CAP, JUNIOR_CAP = 29, 69
FIT_GAMING_CAP = 69  # any anti-gaming flag caps the displayed fit here (band B at best) and the row stays flagged
GAMING_FLAGS = ("jd_echo", "skills_only", "keyword_block", "years_inconsistent", "prompt_injection", "hidden_text")
FLOOR = 30  # scoring.md anchors: in-family scores are never below 30 (bad_fit 30-54, junior 30-69); only wrong_placement may go lower
NEEDS_PERSON_REASON = "Needs OCR or human read"
# Keyword fallback cap (rules-2026.12.4): a keyword score is never shown above the top of Band C when
#  - the AI read this CV and could not assess it (refusal, unusable reply, low confidence): a gamed CV must not choose the keyword scorer;
#  - the AI was unavailable for everyone (degraded mode) and the CV carries any integrity finding: keyword rules cannot weigh manipulation.
FALLBACK_CAP = 54
AI_UNASSESSED = UNASSESSED
UNASSESSED_NOTE = "The AI could not assess this CV; keyword score capped at 54"
MANIPULATION_NOTE = "Keyword rules cannot weigh a CV with possible manipulation; capped at 54 until a person reviews it"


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
    years_check: dict | None = None  # {"claimed": 10, "dated": 4.5} when the CV claims more years than its dated roles support
    flags: list = field(default_factory=list)  # "jd_echo": a cited line only repeats the job text
    sort_by: str = "checklist"  # what `score` is: the checklist arithmetic, or the model's holistic fit (assess_v2)
    fit: int | None = None  # the model's fit after the caps below; None = no fit for this row (rules-only, or an assess_v1 reply)
    fit_reason: str = ""
    fit_evidence: list = field(default_factory=list)  # [{line_id, quote}] copied from the CV by id
    fit_capped: str | None = None  # why the fit was capped: "gaming_flag" | "no_evidence"
    checklist_score: int | None = None  # the weighted checklist score of the same replies, always kept
    fallback_capped: str | None = None  # keyword row held at FALLBACK_CAP: "ai_unassessed" | "manipulation"


# ---- anti-stuffing: a skill that only appears in a skills list is not evidence of work
LISTED_CREDIT = 0.5  # a skill only listed in a skills section is "partial" at most; its points are capped as a group (below)
LISTED_MAX_POINTS = 4.0
_SKILL_HEAD = re.compile(r"(?i)^\s*(?:key\s+|core\s+|technical\s+|tech\s+)?(?:skills?|technologies|tech\s*stack|keywords?|competenc\w+|expertise|kỹ\s*năng.*|công\s*nghệ.*|chuyên\s*môn)\s*[:\-–]?\s*$")
_OTHER_HEAD = re.compile(
    r"(?i)^\s*(?:work\s+)?(?:experience|employment|work\s+history|professional\s+experience|education|projects?|certifications?|languages?|summary|profile|"
    r"objective|achievements|awards|interests|references|kinh\s*nghiệm.*|học\s*vấn|dự\s*án|chứng\s*chỉ|ngoại\s*ngữ|mục\s*tiêu.*)\s*[:\-–]?\s*$")
_SKILL_INLINE = re.compile(r"(?i)^\s*(?:key\s+|core\s+|technical\s+|tech\s+)?(?:skills?|technologies|tech\s*stack|keywords?|competenc\w+|kỹ\s*năng|công\s*nghệ)\s*[:\-–]\s*\S")


def _list_like(t: str) -> bool:
    items = [x for x in re.split(r"\s*[,;|•·/]\s*", t) if x.strip()]
    return len(items) >= 5 and sum(len(x.split()) for x in items) / len(items) <= 2.5 and not re.search(r"[.!?]\s*$|\d{4}", t)


def listed_only_ids(lines: list[Line]) -> set[str]:
    """Ids of lines that are a skills/keywords list: inside a Skills section, a 'Skills: a, b, c' line, or a bare comma list."""
    out: set[str] = set()
    in_skills = False
    for ln in lines:
        if ln.zone:
            continue
        t = ln.text.strip()
        parts = re.split(r"\s*/\s*", t)  # bilingual headings: "KỸ NĂNG / SKILLS"
        if any(_SKILL_HEAD.match(x) for x in parts):
            in_skills = True
            continue
        if any(_OTHER_HEAD.match(x) for x in parts):
            in_skills = False
            continue
        if in_skills or _SKILL_INLINE.match(t) or _list_like(t):
            out.add(ln.id)
    return out


_STOP = {"with", "from", "that", "this", "have", "years", "year", "experience", "working", "work", "and", "the", "for", "using", "good", "strong",
         "knowledge", "ability", "skills", "skill", "level", "kinh", "nghiem"}


def _toks(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#.]{4,}", rules.fold(text).lower()) if t not in _STOP}


def _item_terms(crit: Criteria) -> dict[str, tuple[list, set[str]]]:
    """id -> (alias patterns, content tokens) for every criterion, from its text, keyword groups and skill aliases."""
    out: dict[str, tuple[list, set[str]]] = {}

    def add(key, text, kws=()):
        aliases = [a.strip() for g in kws for a in str(g).split("|") if a.strip()]
        pats = [p for a in [text, *aliases] if a for p in [*rules.term_patterns(a), rules._alias_re(a)]]
        out[key] = (pats, _toks(" ".join([text, *aliases])))

    for i, m in enumerate(crit.must_haves, 1):
        add(f"m{i}", m.get("text", ""), m.get("keywords", []))
    for i, m in enumerate(crit.nice_to_haves, 1):
        add(f"n{i}", m.get("text", ""), m.get("keywords", []))
    for i, t in enumerate(crit.skills, 1):
        add(f"s{i}", t)
    return out


def _relevant(line: Line, terms: tuple[list, set[str]]) -> bool:
    pats, toks = terms
    return any(p.search(line.text) for p in pats) or bool(toks & _toks(line.text))


def echo_ids(lines: list[Line], crit: Criteria) -> set[str]:
    """Lines that only repeat the job text: a must-have sentence pasted back, or a line made almost entirely of criteria words."""
    crit_toks = set().union(*(t for _, t in _item_terms(crit).values())) if (crit.must_haves or crit.skills or crit.nice_to_haves) else set()
    sentences = [re.sub(r"\W+", " ", rules.fold(m.get("text", "")).lower()).strip() for m in [*crit.must_haves, *crit.nice_to_haves]]
    out = set()
    for ln in lines:
        if ln.zone:
            continue
        flat = re.sub(r"\W+", " ", rules.fold(ln.text).lower()).strip()
        hit = [x for x in sentences if len(x) >= 20 and x in flat]
        if len(hit) >= 3 or any(len(x) / max(1, len(flat)) >= 0.8 for x in hit):  # the job sentences pasted back, little else on the line
            out.add(ln.id)
            continue
        lt = _toks(ln.text)
        if len(lt) >= 12 and not re.search(r"\d", ln.text) and len(lt & crit_toks) / len(lt) >= 0.85:  # a bare run of job words, no figures
            out.add(ln.id)
    return out


# ---- keyword blocks: a line or skills section that is mostly job terms, whose terms no work-history line backs
KB_MIN_TERMS = 5  # a block lists at least this many of the job's skill / must-have / nice-to-have terms ...
KB_MAX_OTHER = 0.4  # ... and at most this share of its items are anything else
KB_MIN_UNSUPPORTED = 0.25  # ... and at least this share of those terms appear in no work-history line (a list that restates the work is fine)
KB_ANCHOR = 10  # a fit that rests on a keyword block may not exceed the stuffing-proof checklist score by more than this
KB_SPLIT = re.compile(r"\s*[,;|•·]\s*")


def _crit_terms(crit: Criteria) -> list[list]:
    """One entry per distinct job term (a skill, or a must-have / nice-to-have keyword with its 'a|b' aliases): its patterns."""
    out, seen = [], set()
    for g in [[str(k) for k in m.get("keywords", [])] for m in [*crit.must_haves, *crit.nice_to_haves]] + [[s] for s in crit.skills]:
        for kw in g:
            aliases = [a.strip() for a in kw.split("|") if a.strip()]
            key = tuple(sorted(a.lower() for a in aliases))
            if aliases and key not in seen:
                seen.add(key)
                out.append([p for a in aliases for p in rules.term_patterns(a)])
    return out


def keyword_blocks(lines: list[Line], crit: Criteria, listed: set[str], echo: set[str], min_terms: int = KB_MIN_TERMS,
                   max_other: float = KB_MAX_OTHER, min_unsupported: float = KB_MIN_UNSUPPORTED) -> list[dict]:
    """Keyword blocks: runs of adjacent skills-list lines (or one dense line) that list >= min_terms job terms with little else, where at least
    `min_unsupported` of those terms occur in no work-history line. -> [{"ids": {line ids}, "terms": [term idx], "unsupported": [term idx]}]."""
    terms = _crit_terms(crit)
    use = [ln for ln in lines if not ln.zone]
    body = [ln for ln in use if ln.id not in listed and ln.id not in echo]
    runs, cur = [], []
    for ln in use:  # adjacent listed lines form one section
        if ln.id in listed:
            cur.append(ln)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    for ln in use:  # a dense line that is not already in a skills section
        if ln.id not in listed and ln.id not in echo and len(KB_SPLIT.split(ln.text)) >= min_terms:
            runs.append([ln])
    out = []
    for run in runs:
        items = [x for ln in run for x in KB_SPLIT.split(re.sub(r"(?i)^\s*[\w\s]{0,24}:\s*", "", ln.text)) if x.strip()]
        hit = [i for i, pats in enumerate(terms) if any(p.search(ln.text) for ln in run for p in pats)]
        kw_items = sum(1 for x in items if any(p.search(x) for pats in terms for p in pats))
        if len(hit) < min_terms or not items or 1 - kw_items / len(items) > max_other:
            continue
        unsup = [i for i in hit if not any(p.search(ln.text) for ln in body if ln not in run for p in terms[i])]
        if len(unsup) / len(hit) >= min_unsupported:
            out.append({"ids": {ln.id for ln in run}, "terms": hit, "unsupported": unsup})
    return out


def keyword_block_hit(kb: list[dict], terms: list, fit_ids: list[str], reason: str) -> bool:
    """The fit rests on a keyword block: a cited line is in one, or the reason names two or more of its unsupported terms."""
    if any(i in b["ids"] for b in kb for i in fit_ids):
        return True
    return sum(1 for b in kb for t in b["unsupported"] if any(p.search(reason) for p in terms[t])) >= 2


_CLAIM = re.compile(r"(?i)\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b(?!\s*old)|\b(\d{1,2})\s*\+?\s*năm\s+kinh\s+nghiệm")


def claimed_years(lines: list[Line]) -> float:
    """The most years any non-dated body line claims ('10 years of Java', '19 years in banking risk', '8 năm kinh nghiệm')."""
    best = 0.0
    for ln in lines:
        if ln.zone or rules.RANGE.search(ln.text):
            continue
        for m in _CLAIM.finditer(ln.text):
            v = float(m.group(1) or m.group(2))
            if 1 <= v <= 50:
                best = max(best, v)
    return best


def band_of(score: int) -> str:
    return "A" if score >= 80 else "B" if score >= 55 else "C" if score >= 30 else "D"


def _round(x: float) -> int:
    return math.floor(x + 0.5)


def _weights(w: dict | None) -> dict:
    w = {**DEFAULT_WEIGHTS, **(w or {})}
    tot = sum(max(0, v) for v in w.values()) or 1
    return {k: max(0, v) * 100 / tot for k, v in w.items()}


def _evidence(lns: list[Line], cap: int = 4) -> list[dict]:
    """Distinct lines only, in order: the same line (id, or page and line number) quoted twice reads as a bug."""
    seen, out = set(), []
    for ln in lns:
        key = (ln.page, ln.n)
        if ln.id in seen or key in seen:
            continue
        seen.update((ln.id, key))
        out.append({"line_id": ln.id, "quote": ln.text})
    return out[:cap]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s.islower() else s


def score(a: Assessment, crit: Criteria, lines: list[Line], weights: dict | None = None, sort_by: str = "checklist",
          doc_flags: tuple | list = ()) -> Score:
    """Verdicts and line ids come from the assessment; code checks the ids, copies the quotes and does the arithmetic.
    sort_by="fit" (needs an assess_v2 reply): the displayed score is the model's fit, only ever capped: 69 when an anti-gaming flag is set
    (jd_echo, skills_only, years_inconsistent, or `doc_flags` prompt_injection / hidden_text), 50 without a valid evidence line, 29 for a wrong family."""
    if a.screened_by == "needs_person":
        return Score(0, "D", "manual_review", NEEDS_PERSON_REASON, RULE_VERSION, [], [], "needs_person")
    w = _weights(weights)
    byid = {ln.id: ln for ln in usable_lines(lines)}
    items, rel_years, yr_ids = a.items, a.relevant_years, a.years_line_ids
    if items is None:  # a row stored before assess_v1: keyword rules on the stored lines
        d = rules_data(lines, crit)
        items, rel_years, yr_ids = d["items"], d["relevant_years"], d["years_line_ids"]
    listed = listed_only_ids(lines)
    echo = echo_ids(usable_lines(lines), crit)
    terms = _item_terms(crit)
    ver, only_listed, listed_n, uses, flags = {}, set(), {}, {}, []
    for it in items:
        ids = [i for i in it.get("line_ids", []) if i in byid]
        v = it.get("verdict")
        v = v if v in ("met", "partial") and ids else "not_found"
        if v != "not_found" and it.get("id") in terms:
            if not any(_relevant(byid[i], terms[it["id"]]) for i in ids):  # cited lines never mention the criterion
                v = "partial" if v == "met" else "not_found"
            elif all(uses.get(i, 0) >= 2 and not any(p_.search(byid[i].text) for p_ in terms[it["id"]][0]) for i in ids):
                # one line cannot back more than two criteria unless it names this one
                v = "partial" if v == "met" else "not_found"
        for i in ids:
            uses[i] = uses.get(i, 0) + 1
        if v == "not_found":
            ids = []
        if v != "not_found" and all(i in echo and i not in listed for i in ids):
            flags.append("jd_echo") if "jd_echo" not in flags else None
        if v != "not_found" and all(i in listed or i in echo for i in ids):  # only a list or a copy of the job text backs it
            v = "partial"
            only_listed.add(it.get("id"))
        ver[it.get("id")] = (v, ids)

    def unit(v, key=None):
        if key in only_listed and v == "partial":
            return 0.0  # earns the capped listed credit below, not a normal partial
        return 1.0 if v == "met" else 0.5 if v == "partial" else 0.0

    def group(prefix, n):
        res = [ver.get(f"{prefix}{i}", ("not_found", [])) for i in range(1, n + 1)]
        listed_n[prefix] = sum(1 for i, (v, _) in enumerate(res, 1) if f"{prefix}{i}" in only_listed and v == "partial")
        return res, sum(unit(v, f"{prefix}{i}") for i, (v, _) in enumerate(res, 1)), [byid[i] for _, ids in res for i in ids[:2]]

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
    years_check = None
    facts_d, _fam, dated_total = rules.extract_rules(usable_lines(lines), crit.role_family)
    dated_roles = [f for f in facts_d if f["kind"] == "role" and f["value"].get("start")]
    if dated_roles:
        dated_rel = rules.union_years([f for f in dated_roles if rules.families_match(f["value"].get("family", "other"), crit.role_family)])
        claim = claimed_years(usable_lines(lines))
        if rel_years > dated_rel + 1.5:  # score years from dated roles, never from the claim
            rel_years = dated_rel
        if claim - dated_total > 1.5:
            years_check = {"claimed": claim, "dated": dated_total}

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
    lst = {"must_haves": ("m", len(crit.must_haves)), "skills": ("s", len(crit.skills)), "nice": ("n", len(crit.nice_to_haves))}
    raw_listed = {k: LISTED_CREDIT * listed_n.get(p_, 0) / max(1, n_) * w[k] * scale for k, (p_, n_) in lst.items()}
    shrink = min(1.0, LISTED_MAX_POINTS / (sum(raw_listed.values()) or 1))  # stuffing a skills list can never buy more than a few points in all
    for key, n, frac, lns, detail in spec:
        mx = _round(w[key] * scale) if n else 0
        pts = round(frac * w[key] * scale + raw_listed.get(key, 0) * shrink, 2) if (n and lns) else 0.0
        parts.append({"part": key, "points": pts, "max": mx, "evidence": _evidence(lns), "detail": detail})
        total += pts
    raw = _round(total)

    # buckets, precedence order
    cv_fam = rules.norm_family(a.role_family)
    if cv_fam == "other":  # the model gave nothing usable: the rules family decides, and the wrong-placement cap still applies
        cv_fam = rules.norm_family(_fam)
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
    if years_check:
        bits.append(f"claims {years_check['claimed']:g} years, dated roles show {years_check['dated']:g}")
    out = Score(final, band, bucket, " · ".join(bits), RULE_VERSION, parts, mh_out, a.screened_by, years_check, flags, checklist_score=final)
    if a.screened_by == "rules_only":
        _cap_fallback(out, a, crit, lines, doc_flags, bits)
    if a.screened_by == "ai" and getattr(a, "fit", None) is not None:
        kb = keyword_blocks(usable_lines(lines), crit, listed, echo)
        _apply_fit(out, a, byid, listed, echo, years_check, doc_flags, n_met, len(crit.must_haves), bucket == "wrong_placement", sort_by == "fit", bits,
                   kb, _crit_terms(crit) if kb else [])
    return out


def _cap_fallback(out: Score, a: Assessment, crit: Criteria, lines: list[Line], doc_flags, bits: list) -> None:
    """Keyword rows: hold the shown score at FALLBACK_CAP (checklist_score keeps the keyword number). The integrity report flags the row."""
    if a.fallback_reason in AI_UNASSESSED:
        kind, note = "ai_unassessed", UNASSESSED_NOTE
    else:
        from ats_core import integrity  # integrity imports this module

        found = any(f in GAMING_FLAGS for f in doc_flags) or integrity.report(None, out, lines, crit, list(doc_flags))["findings"]
        if not found:
            return
        kind, note = "manipulation", MANIPULATION_NOTE
    out.fallback_capped = kind
    if out.score > FALLBACK_CAP:
        out.score = FALLBACK_CAP
        out.band = band_of(FALLBACK_CAP)
        if out.bucket in ("good", "best_fit"):
            out.bucket = "bad_fit"
    out.reason = " · ".join([f"{out.score}", out.band, *bits[2:], note])


def _apply_fit(out: Score, a: Assessment, byid: dict, listed: set, echo: set, years_check, doc_flags, n_met: int, n_must: int,
               wrong: bool, use: bool, bits: list, kb: list, kb_terms: list) -> None:
    """The model's fit, with the two caps. Code never recomputes it. Fills the fit fields always; takes over score and band only when `use`."""
    fl = [i for i in a.fit_line_ids if i in byid][:3]
    fit, capped = int(a.fit), None
    if not fl and fit > FIT_NO_EVIDENCE_CAP:
        fit, capped = FIT_NO_EVIDENCE_CAP, "no_evidence"
    flags = list(out.flags)
    if fl and all(i in listed or i in echo for i in fl) and any(i in listed for i in fl) and "skills_only" not in flags:
        flags.append("skills_only")  # the fit rests on a skills list (and job-text copies) alone
    if fl and all(i in echo and i not in listed for i in fl) and "jd_echo" not in flags:
        flags.append("jd_echo")
    if kb and "keyword_block" not in flags and keyword_block_hit(kb, kb_terms, fl, a.fit_reason):
        flags.append("keyword_block")  # the fit cites, or its reason leans on, a run of job keywords no work line backs
    if years_check and "years_inconsistent" not in flags:
        flags.append("years_inconsistent")
    flags += [f for f in doc_flags if f in GAMING_FLAGS and f not in flags]
    shown = calibrated(fit)  # the displayed 0-100: the raw fit through the order-preserving label map; the caps below act on it
    if any(f in GAMING_FLAGS for f in flags) and shown > FIT_GAMING_CAP:
        shown, capped = FIT_GAMING_CAP, "gaming_flag"
    if "keyword_block" in flags and shown > max(FLOOR, out.checklist_score + KB_ANCHOR):
        shown, capped = max(FLOOR, out.checklist_score + KB_ANCHOR), "gaming_flag"
    out.fit, out.fit_reason, out.fit_capped = fit, a.fit_reason, capped  # out.fit stays the model's own number
    out.fit_evidence = _evidence([byid[i] for i in fl])
    out.flags = [f for f in flags if f in ("jd_echo", "skills_only", "keyword_block")] + [f for f in out.flags if f not in ("jd_echo", "skills_only", "keyword_block")]
    if not use:
        return
    fit = shown
    final = min(fit, WRONG_CAP) if wrong else fit
    out.score, out.band, out.sort_by = final, band_of(final), "fit"
    out.bucket = "wrong_placement" if wrong else "bad_fit" if final < 55 else "good" if final < 80 or n_met < n_must else "best_fit"
    out.reason = " · ".join([f"{final}", out.band, a.fit_reason or "fit judged as a whole", f"{n_met}/{n_must} must-haves"]
                            + ([f"fit capped at {final} ({capped})"] if capped and final == fit else []))
