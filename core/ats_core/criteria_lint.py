"""Criteria lint: protected-attribute criteria are refused when a job is created or seeded (EN + VI), and tenant rules that cap or
demote a candidate may only look at whitelisted fact kinds. Text is matched after lower-casing and stripping Vietnamese accents."""
from __future__ import annotations

import re
import unicodedata

# Fact kinds a tenant rule (cap_band, cap_bucket, never_rank_first) may reference. Never education, university, age or anything personal.
RULE_FACT_KINDS = frozenset({"assessment"})
RULE_ACTIONS = ("cap_band", "cap_bucket", "never_rank_first")

PROTECTED: dict[str, list[str]] = {
    "age": [r"\bunder\s*\d{2}\b", r"\bunder\s*\d{2}\s*(years|yrs|yo)\b", r"\bage\b.{0,12}\d{2}", r"\d{2}\s*(years old|yrs old|y/o|tuoi)\b", r"\btuoi\b",
            r"\byoung(er)?\b", r"\bdigital native", r"\bno older than\b", r"\bdate of birth\b", r"\bnam sinh\b", r"\bsinh nam\b", r"\btre tuoi\b"],
    "gender": [r"\b(male|female|gender|sex)\b", r"\b(men|women|man|woman)\s+only\b", r"\bgioi tinh\b", r"\bnam gioi\b", r"\bnu gioi\b",
               r"\bphai (nam|nu)\b", r"\bnam\s*/\s*nu\b", r"\bnu\s*/\s*nam\b", r"\bchi nhan (nam|nu)\b"],
    "marital or family status": [r"\bmarried\b", r"\bunmarried\b", r"\bsingle\b(?!\s+(point|source|sign|page|view|tenant))", r"\bmarital\b",
                                 r"\bchildren\b", r"\bkids\b", r"\bfamily status\b", r"\bket hon\b", r"\bdoc than\b", r"\bco gia dinh\b",
                                 r"\bhon nhan\b", r"\bcon nho\b", r"\btinh trang gia dinh\b"],
    "ethnicity": [r"\bethnic", r"\brace\b", r"\bracial\b", r"\bskin colou?r\b", r"\bdan toc\b", r"\bchung toc\b"],
    "religion": [r"\breligio", r"\bchristian\b", r"\bbuddhist\b", r"\bmuslim\b", r"\bcatholic\b", r"\bton giao\b", r"\bphat giao\b", r"\bthien chua giao\b"],
    "hometown or region": [r"\bhometown\b", r"\bplace of birth\b", r"\bborn in\b", r"\bnative (of|place)\b", r"\bque quan\b", r"\bnoi sinh\b",
                           r"\bho khau\b", r"\bnguoi (mien|ha noi|sai gon)\b", r"\bfrom the (north|south|central)\b"],
    "health": [r"\bhealth (condition|status|problem|history)\b", r"\bgood health\b", r"\bhealthy\b", r"\bmedical (history|condition)\b", r"\bdisabilit",
               r"\bdisabled\b", r"\bhiv\b", r"\bsuc khoe\b", r"\bkhuyet tat\b", r"\btien su benh\b", r"\bbenh\b"],
    "pregnancy": [r"\bpregnan", r"\bmaternity\b", r"\bmang thai\b", r"\bthai san\b", r"\bsap sinh\b"],
    "termination or blacklist check": [r"\b(not|never|no)\b.{0,20}\b(previously |been |prior )?(terminated|fired|dismissed|sacked)\b", r"\bno prior termination",
                                       r"\bblack ?list", r"\bdo.not.rehire\b", r"\b(chua tung|khong bi|khong tung bi)\b.{0,15}\bsa thai\b", r"\bda tung bi sa thai\b",
                                       r"\bdanh sach den\b", r"\bbi sa thai\b"],
    "photo or appearance": [r"\bphoto", r"\bpicture of\b", r"\bheadshot\b", r"\bappearance\b", r"\bgood.looking\b", r"\battractive\b", r"\bheight\b.{0,10}\d",
                            r"\bweight\b.{0,10}\d", r"\bngoai hinh\b", r"\bchieu cao\b", r"\bcan nang\b", r"\banh the\b", r"\bhinh anh ca nhan\b"],
}
_COMPILED = {k: [re.compile(p) for p in v] for k, v in PROTECTED.items()}


class LintError(ValueError):
    def __init__(self, findings: list[dict]):
        self.findings = findings
        super().__init__("; ".join(f["message"] for f in findings))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def scan_text(text: str) -> list[tuple[str, str]]:
    n = norm(text)
    out = []
    for cat, pats in _COMPILED.items():
        for p in pats:
            m = p.search(n)
            if m:
                out.append((cat, m.group(0)))
                break
    return out


def _strings(v, path: str):
    if isinstance(v, str):
        yield path, v
    elif isinstance(v, dict):
        for k, x in v.items():
            yield from _strings(x, f"{path}.{k}" if path else str(k))
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from _strings(x, f"{path}[{i}]")


def lint_criteria(criteria: dict, job_id: str = "") -> list[dict]:
    """Findings for protected-attribute criteria. `role_family` is a controlled value and skipped."""
    out = []
    for path, text in _strings({k: v for k, v in (criteria or {}).items() if k != "role_family"}, ""):
        for cat, hit in scan_text(text):
            out.append({"job_id": job_id, "path": path, "category": cat, "match": hit,
                        "message": f'Job {job_id or "?"}, criterion {path}: "{text[:60]}" refers to {cat} ("{hit}"). '
                                   "A criterion must describe skills, experience or results, never a protected attribute. Remove or rewrite it."})
    return out


def lint_rules(rules: list[dict]) -> list[dict]:
    out = []
    for i, rule in enumerate(rules or []):
        acts = [a for a in RULE_ACTIONS if a in rule]
        if not acts:
            continue
        kind = (rule.get("when_fact") or {}).get("kind")
        if kind not in RULE_FACT_KINDS:
            out.append({"job_id": "", "path": f"rules[{i}].when_fact.kind", "category": "rule fact kind", "match": str(kind),
                        "message": f'Rule {i + 1} ({", ".join(acts)}) looks at fact kind "{kind}". A rule that caps or demotes a candidate may only use: '
                                   f'{", ".join(sorted(RULE_FACT_KINDS))} (assessment results), never education, university, age or personal facts.'})
        for path, text in _strings(rule.get("when_fact") or {}, f"rules[{i}].when_fact"):
            for cat, hit in scan_text(text):
                out.append({"job_id": "", "path": path, "category": cat, "match": hit,
                            "message": f'Rule {i + 1}: "{text[:60]}" refers to {cat} ("{hit}"). Rules may not use protected attributes.'})
    return out


def assert_criteria(criteria: dict, job_id: str = "") -> None:
    f = lint_criteria(criteria, job_id)
    if f:
        raise LintError(f)


def assert_rules(rules: list[dict]) -> None:
    f = lint_rules(rules)
    if f:
        raise LintError(f)
