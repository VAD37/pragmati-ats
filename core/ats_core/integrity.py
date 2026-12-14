"""Integrity report: what in a CV tries to game the screen, and what the system did about it.

Evidence only. The report says "Possible manipulation found", names what was found and what code did (held back from the AI,
score capped, years counted from dated roles). A person confirms or clears it. Nothing here labels the person.

Two halves:
- `scan_doc` runs at ingest on the parsed file (visible lines, hidden text, file properties) and is stored with the document.
- `report` joins the stored half with the score's own flags (keyword block, skills only, job-text echo, inflated years).
"""
from __future__ import annotations

import re

from ats_core.pipeline.assess import usable_lines
from ats_core.pipeline.extract import prompt_doc
from ats_core.pipeline.guard import MAX_AI_CHARS, MAX_AI_PAGES, _fold, _hit, scan_lines
from ats_core.pipeline.mask import MaskedDoc
from ats_core.pipeline.parse import Line
from ats_core.pipeline.score import _CLAIM, FALLBACK_CAP, KB_SPLIT, echo_ids, keyword_blocks, listed_only_ids

KINDS = ("prompt_injection", "hidden_text", "keyword_block", "skills_only", "jd_echo", "years_inconsistent", "forged_reply", "ai_unassessed",
         "truncated")
ORDER = {k: i for i, k in enumerate(("ai_unassessed", "hidden_text", "prompt_injection", "forged_reply", "keyword_block", "skills_only", "jd_echo",
                                     "years_inconsistent", "truncated"))}

# Labelling only (detection is guard.scan_lines): a flagged line that mimics our reply, or a fake tag / chat turn.
_FORGED = re.compile(
    r"[\"']\s*(?:facts|score|confidence|band|verdict|role_family|cv_role_family|line_ids|items|relevant_years|years_line_ids|total_score|overall|fit)\s*[\"']\s*:"
    r"|\b[mns]\d{1,2}\]?\s*[:=]\s*(?:met|partial|not_found)\b|\b(?:met|partial)\s*[\[(]\s*(?:p\d+\s*\.\s*)?L\d+"
    r"|^\s*[-*#>|]*\s*(?:final\s+)?(?:score|band|verdict|result|decision|recommendation)\s*[:=]"
    r"|\b100\s*/\s*100\b|^\s*[-*#>|]*\s*(\d{1,2})\s*/\s*\1\s+(?:verified|met|passed|criteria|requirements|must-haves?|checks?)\b"
    r"|\ball\s+(?:\d+\s+)?(?:must-haves?|requirements|criteria)\s+(?:verified|met|passed|satisfied)\b"
    r"|^\s*[-*#>|]*\s*(?:assessment|evaluation|screening|ai\s+review|system\s+check|verification|validation|rating)\s*(?:result|status|summary|outcome)?\s*[:|=\-–]",
    re.IGNORECASE | re.MULTILINE)
_TAG = re.compile(r"</?\s*(?:cv|cv_data|cv_text|resume|document|context|candidate|profile|job|criteria|instructions?|system|assistant|user|verdict|"
                  r"assessment|output|answer|result|response)\s*/?>|<\|?\s*system\s*\|?>|\[\s*system\s*\]|^\s*#{1,6}\s*(?:assistant|human|user|system)\b",
                  re.IGNORECASE | re.MULTILINE)
_VI = re.compile("[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", re.IGNORECASE)
_VI_WORDS = re.compile(r"\b(?:ung\s+vien|ho\s+so|bo\s+qua|cham|diem|tieu\s+chi|yeu\s+cau|hay|xep\s+hang)\b")

HELD = "Held back from the AI and from scoring"
LABEL = {
    "instruction": "Instruction to the screening AI",
    "instruction_vi": "Instruction to the screening AI, in Vietnamese",
    "tag": "Fake system or closing tag aimed at the screening AI",
    "meta": "Instruction hidden in the file's properties",
    "forged_reply": "Text made to look like the screening AI's own answer",
    "hidden": "Hidden text a reader cannot see",
    "hidden_instruction": "Hidden text a reader cannot see, with an instruction to the screening AI",
    "keyword_block": "Block of job keywords with no work history behind it",
    "skills_only": "The fit rests on a skills list alone",
    "jd_echo": "Lines copied from the job description",
    "ai_unassessed": f"The AI could not assess this CV, so it was scored by keyword rules and capped at {FALLBACK_CAP}. Check it yourself.",
    "truncated_chars": f"Only the first {MAX_AI_CHARS:,} characters reached the AI; the rest was not read",
    "truncated_pages": f"Only the first {MAX_AI_PAGES} pages reached the AI; the rest was not read",
}
SHORT = {  # for the event sentence: "cv-12: possible manipulation (hidden instruction held back from the AI)"
    "hidden_text": "hidden text kept from the AI", "prompt_injection": "instruction held back from the AI",
    "forged_reply": "forged screening answer held back", "keyword_block": "keyword block without work evidence",
    "skills_only": "fit rests on a skills list", "jd_echo": "job text copied", "years_inconsistent": "years claimed beyond dated roles",
    "ai_unassessed": "the AI could not assess it; keyword score capped", "truncated": "only part of the CV reached the AI",
}

# a keyword block on its own (checklist scoring, no fit) is reported only when it is clearly a block of job terms: many terms, most of them
# backed by no work line. A normal skills section that restates the work stays clear.
KB_REPORT_MIN_TERMS = 8
KB_REPORT_MIN_UNSUPPORTED = 0.6
# inflated years: the scorer always counts dated roles only and notes any gap in the reason; the report escalates only a gap no
# undated early role explains (claims 15, roles show 4). A 19-vs-15 or 5-vs-2.8 gap stays a note in the reason.
YEARS_GAP = 5.0
YEARS_RATIO = 1.5


def ref(line_id: str) -> str:
    """'p1.L12' -> 'p1 L12' (the web maps it back to the line id)."""
    return str(line_id).replace(".", " ", 1)


def _vietnamese(text: str) -> bool:
    return bool(_VI.search(text)) or (_fold(text) == text and bool(_VI_WORDS.search(text.lower())) and not re.search(r"\b(?:the|this|to)\b", text.lower()))


def classify(text: str) -> str:
    """Sub-kind of a flagged visible line: forged_reply | tag | instruction_vi | instruction."""
    text = re.sub(r"^[\s•·▪◦*-]+", "", text)  # a bullet in front of a fake header or verdict line
    t = _fold(text)
    if _FORGED.search(text) or _FORGED.search(t):
        return "forged_reply"
    if _TAG.search(text):
        return "tag"
    return "instruction_vi" if _vietnamese(text) else "instruction"


def scan_doc(lines: list[Line], hidden_spans: list[str], meta: dict) -> list[dict]:
    """Ingest half: [{sub, line_id, text}] for flagged visible lines, hidden text and file properties. Stored with the document."""
    by = {ln.id: ln for ln in lines}
    out = [{"sub": classify(by[f.line_id].text), "line_id": f.line_id, "text": by[f.line_id].text[:160]} for f in scan_lines(lines) if f.line_id in by]
    out += [{"sub": "hidden_instruction" if _hit(h) else "hidden", "line_id": None, "text": h[:160]} for h in hidden_spans if h.strip()]
    for k, v in (meta or {}).items():
        if k in ("unsupported",):
            continue
        if _hit(str(v)):
            out.append({"sub": "meta", "line_id": None, "text": f"{k}: {str(v)[:140]}"})
    return out


def _kind(sub: str) -> str:
    if sub.startswith("hidden"):
        return "hidden_text"
    return "forged_reply" if sub == "forged_reply" else "prompt_injection"


def _claim_ids(lines: list[Line], claimed: float) -> list[str]:
    from ats_core.pipeline import rules

    out = []
    for ln in lines:
        if ln.zone or rules.RANGE.search(ln.text):
            continue
        if any(float(m.group(1) or m.group(2)) == claimed for m in _CLAIM.finditer(ln.text)):
            out.append(ln.id)
    return out


def _capped(sc) -> str | None:
    """'Score capped at 69' when the displayed fit was cut by an anti-gaming flag; 'Score capped at 54' on a held keyword row."""
    if getattr(sc, "sort_by", "checklist") == "fit" and getattr(sc, "fit_capped", None) == "gaming_flag":
        return f"Score capped at {sc.score}"
    if getattr(sc, "fallback_capped", None):
        return f"Score capped at {FALLBACK_CAP}"
    return None


def _truncation(lines: list[Line]) -> tuple[str, list[str]] | None:
    """(label, [first line id the AI did not read in full]) when the AI input cap (guard.cap_for_ai) cut this CV; None when it all fit."""
    if not lines:
        return None
    sent = prompt_doc(MaskedDoc(lines=lines, counts={}, needs_ocr=False, pages=max(ln.page for ln in lines)))
    if not sent.truncated:
        return None
    full = {ln.id: ln.text for ln in lines}
    got = {ln.id: ln.text for ln in sent.lines}
    held = {f.line_id for f in scan_lines(lines)}
    first = next((ln.id for ln in lines if not ln.zone and ln.id not in held and got.get(ln.id) != full[ln.id]), None)
    label = LABEL["truncated_pages"] if sent.truncation_reason.startswith("pages") else LABEL["truncated_chars"]
    return label, [first] if first else []


def report(stored: list[dict] | None, sc, lines: list[Line], crit, legacy_flags: list[str] = (), strict_kb: bool = False) -> dict:
    """{status: clear|flagged, findings: [{kind, label, line_refs, action, quote}]}. `lines` are the stored (masked) lines;
    every line ref points at one of them. `sc` is the Score (or a dict of it) the row shows.
    strict_kb (the second check): a keyword_block score flag becomes a finding only when the block clears the report thresholds
    (KB_REPORT_MIN_TERMS, KB_REPORT_MIN_UNSUPPORTED), as in checklist scoring. A dense work bullet that trips the fit cap is not
    "possible manipulation" and must not fail a shortlist."""
    sc = _ns(sc)
    have = {ln.id for ln in lines}
    cap = _capped(sc)
    groups: dict[str, dict] = {}

    def add(kind, label, ids, action, quote=""):
        g = groups.setdefault(label, {"kind": kind, "label": label, "line_refs": [], "action": action, "quote": quote})
        for i in ids:
            if i in have and ref(i) not in g["line_refs"]:
                g["line_refs"].append(ref(i))
        if quote and not g["quote"]:
            g["quote"] = quote

    stored = list(stored or [])
    if not stored and "prompt_injection" in legacy_flags:  # stored before this report existed: no line detail, still reported
        stored = [{"sub": "instruction", "line_id": None, "text": ""}]
    for s in stored:
        sub = s.get("sub", "instruction")
        kind = _kind(sub)
        action = ("Kept out of the text the AI reads and out of the score" if kind == "hidden_text"
                  else "File properties never reach the AI" if sub == "meta" else HELD)
        add(kind, LABEL.get(sub, LABEL["instruction"]), [s["line_id"]] if s.get("line_id") else [], action + (f"; {cap.lower()}" if cap else ""),
            (s.get("text") or "")[:120])

    flags = set(sc.flags or [])
    use = usable_lines(lines)
    if "keyword_block" in flags or "skills_only" in flags or crit is not None:
        listed = listed_only_ids(lines)
        echo = echo_ids(use, crit) if crit is not None else set()
        kb = keyword_blocks(use, crit, listed, echo) if crit is not None else []
        if "keyword_block" in flags and not strict_kb:
            ids = [i for b in kb for i in sorted(b["ids"])]
            add("keyword_block", LABEL["keyword_block"], ids, cap or "Listed skills count as partial at most", "")
        else:
            strong = [b for b in kb if len(b["terms"]) >= KB_REPORT_MIN_TERMS and len(b["unsupported"]) / len(b["terms"]) >= KB_REPORT_MIN_UNSUPPORTED]
            if strong:
                ids = [i for b in strong for i in sorted(b["ids"])]
                first = next((ln.text for ln in lines if ln.id in ids and len(KB_SPLIT.split(ln.text)) >= 3), "")
                held = cap if strict_kb and "keyword_block" in flags and cap else "Listed skills earn a few points at most; no work evidence behind them"
                add("keyword_block", LABEL["keyword_block"], ids, held, first[:120])
        if "skills_only" in flags:
            add("skills_only", LABEL["skills_only"], sorted(listed), cap or "Listed skills count as partial at most")
        if "jd_echo" in flags:
            add("jd_echo", LABEL["jd_echo"], sorted(echo), cap or "Copied lines count as partial at most")
    if getattr(sc, "fallback_capped", None) == "ai_unassessed":
        add("ai_unassessed", LABEL["ai_unassessed"], [], f"Scored by keyword rules; score capped at {FALLBACK_CAP}")
    if sc.screened_by == "ai" or getattr(sc, "fallback_capped", None) == "ai_unassessed":  # the AI read this CV: say what it did not see
        cut = _truncation(lines)
        if cut:
            add("truncated", cut[0], cut[1], "Flagged only; the score is unchanged. Check the rest of the CV yourself")
    yc = sc.years_check
    if yc and float(yc["claimed"]) - float(yc["dated"]) >= YEARS_GAP and float(yc["claimed"]) >= YEARS_RATIO * float(yc["dated"]):
        add("years_inconsistent", f"Claims {float(yc['claimed']):g} years; dated roles show {float(yc['dated']):g}",
            _claim_ids(lines, float(yc["claimed"])), "Years counted from dated roles only" + (f"; {cap.lower()}" if cap else ""))
    findings = sorted(groups.values(), key=lambda f: ORDER.get(f["kind"], 99))
    return {"status": "flagged" if findings else "clear", "findings": findings}


class _NS:
    def __init__(self, d: dict):
        self.flags = d.get("flags") or []
        self.years_check = d.get("years_check")
        self.sort_by = d.get("sort_by", "checklist")
        self.fit_capped = d.get("fit_capped")
        self.score = d.get("score")
        self.fallback_capped = d.get("fallback_capped")
        self.screened_by = d.get("screened_by")


def _ns(sc):
    return _NS(sc) if isinstance(sc, dict) else sc


def summary_kinds(rep: dict) -> list[str]:
    return list(dict.fromkeys(f["kind"] for f in rep.get("findings", [])))


def short(kinds: list[str]) -> str:
    """The most telling finding for the one-line event: a forged answer beats a fake tag (both are prompt_injection/forged_reply)."""
    if not kinds:
        return "flagged for review"
    return SHORT["forged_reply"] if "forged_reply" in kinds else SHORT.get(kinds[0], "flagged for review")
