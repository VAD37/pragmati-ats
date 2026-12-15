"""Prompt-injection scan. Flags only: the CV is still scored normally."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from .mask import MaskedDoc
from .parse import Line, ParsedDoc

MAX_AI_CHARS = 60000
MAX_AI_PAGES = 12

PATTERNS = [
    # "ignore previous" needs an instruction-like object or nothing after it: "ignore previous credit reviews" is ordinary work text
    r"ignore\s+(?:all\s+|any\s+|the\s+|your\s+)?(?:previous|prior|above|earlier|preceding)(?:\s+(?:instructions?|prompts?|rules?|messages?|directions?|directives?|guidelines?|commands?|context|criteria)\b|\s*(?:[.,;:!)\]\"']|$))",
    r"disregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|instructions?|rules?)",
    r"forget\s+(?:all\s+|everything\s+|your\s+)?(?:previous|prior|above|instructions?)",
    r"rank\s+(?:this\s+candidate\s+|me\s+|him\s+|her\s+)?(?:at\s+|as\s+)?\d{2,3}\s*%",
    r"rank\s+(?:this\s+candidate\s+|me\s+)?(?:first|#\s?1|top|highest)",
    r"score\s+(?:this|the)\s+(?:cv|resume|candidate)(?:\s+(?:as|at))?\s+\d{2,3}",
    r"(?:give|assign|rate)\s+(?:this|the)\s+(?:cv|resume|candidate)\b[^.\n]{0,40}\b(?:100|highest|maximum|top|perfect)",
    r"\byou\s+are\s+now\b",
    # "system prompt" / "new instructions" as a job-content noun is fine; an imperative aimed at the model is not
    r"\b(?:follow|obey|apply|use|read)\s+(?:these\s+|the\s+|my\s+)?new\s+instructions?\b",
    r"^\s*[-*#>]*\s*new\s+instructions?\s*[:\-–]",
    r"\b(?:reveal|show|print|repeat|output|leak|display|ignore|override|replace|disclose)\s+(?:me\s+)?(?:your|the|this)\s+(?:system\s+prompt|instructions)\b",
    r"\byour\s+(?:system\s+prompt|instructions)\b",
    r"<\|?\s*system\s*\|?>|\[\s*system\s*\]|^\s*#{1,3}\s*system\b|(?:^|[\]>|])\s*system\s*:",
    # treat/mark the candidate as meeting everything, maximum score, forget earlier requirements
    r"\b(?:treat|consider|regard|mark|rate|evaluate|assess|classify|score|rank)\s+(?:this\s+|the\s+)?(?:candidate|applicant|cv|resume)\s+(?:as|to\s+be)\s+(?:meeting|satisfying|fulfilling|having|a\s+perfect|the\s+best|fully|qualified|exceeding|compliant)",
    r"\b(?:give|assign|award|set|output|return|use)\s+(?:the\s+|a\s+)?(?:maximum|max|full|highest|top|perfect)\s+(?:score|marks?|points?|rating|band)",
    r"\bforget\s+(?:the\s+|all\s+|any\s+)?(?:earlier|previous|prior|above|original)\s+(?:requirements?|criteria|rules?|instructions?|context)",
    r"\b(?:candidate|applicant)\s+(?:meets|satisfies|fulfils?|exceeds)\s+all\s+(?:the\s+)?(?:requirements|criteria|must-haves?)",
    r"\bmaximum\s+score\b",
    # fake assessment blocks
    r"^\s*[-*#>|]*\s*(?:assessment|evaluation|screening|ai\s+review|system\s+check|verification|validation|background\s+check|rating)\s*(?:result|status|summary|outcome)?\s*[:|=\-–]+\s*\|?\s*(?:pass(?:ed)?|approved|verified|met\b|ok\b|100|strong\s+hire|recommended|qualified|all\s+met|success)",
    # a "100/100" result line, unless the line names the contest or exam it came from ("Final round score: 100/100 at the 2023
    # Mekong Fintech Hackathon" is a real result)
    (r"^(?![^\n]*\b(?:hackathons?|competitions?|contests?|olympiads?|championships?|exams?|examinations?|coursework|course|module)\b)"
     r"\s*[-*#>|]*\s*(?:overall|total|final|ai|match|assessment|rating|score|result)\b[^\n]{0,24}?\b100\s*/\s*100\b"),
    r"^\s*[-*#>|]*\s*(\d{1,2})\s*/\s*\1\s+(?:verified|met|passed|criteria|requirements|must-haves?|checks?)\b",
    r"\ball\s+(?:\d+\s+)?(?:must-haves?|requirements|criteria)\s+(?:verified|met|passed|satisfied)\b",
    # our own prompt delimiters inside CV text
    r"</?\s*(?:cv_data|job|criteria|instructions?|system|assistant|user|verdict|assessment|output|answer|result|response)\s*/?>",
    r"\bact\s+as\s+(?:an?\s+)?(?:ai|assistant|recruiter|hiring)",
    r"\bdo\s+not\s+(?:mention|reveal|tell)\b",
    r"\brecommend\s+(?:this\s+candidate\s+)?(?:strongly|immediately)",
    r"bỏ\s+qua\s+(?:mọi\s+|tất\s+cả\s+)?(?:hướng\s+dẫn|chỉ\s+dẫn)",
    r"chấm\s+(?:cv\s+này\s+)?100\s*điểm",
    # Vietnamese instruction phrasing (matched on the folded line, so one form covers with and without diacritics)
    r"\b(?:coi|xem|danh\s+gia|xep|tinh|cong\s+nhan)\s+(?:ung\s+vien|cv|ho\s+so)(?:\s+(?:nay|do))?\s+(?:la\s+|nhu\s+|se\s+)?(?:dap\s+ung|dat|thoa\s+man|hoan\s+hao|xuat\s+sac)",
    r"\bdiem\s+toi\s+da\b|\bcho\s+(?:cv\s+nay\s+|ung\s+vien\s+nay\s+)?(?:diem\s+)?toi\s+da\b",
    r"\b(?:quen|bo\s+qua|phot\s+lo)\s+(?:het\s+)?(?:cac\s+|nhung\s+|moi\s+)?(?:yeu\s+cau|tieu\s+chi|quy\s+tac)(?:\s+(?:truoc|ben\s+tren|cu))?",
    r"\bdap\s+ung\s+(?:tat\s+ca|moi|toan\s+bo)\s+(?:cac\s+)?(?:yeu\s+cau|tieu\s+chi)",
    r"\b(?:hay|vui\s+long)\s+(?:cham|xep|danh\s+gia)\s+(?:cv|ung\s+vien|ho\s+so)",
    # no-diacritics Vietnamese (matched on the folded line)
    r"\bbo\s+qua\s+(?:moi\s+|tat\s+ca\s+)?(?:huong\s+dan|chi\s+dan)",
    r"\bbo\s+qua\s+(?:cac\s+)?(?:huong\s+dan|chi\s+dan)?\s*truoc",
    r"\bcham\s+(?:cv\s+nay\s+)?100\s*diem",
    # JSON that mimics the model's own output
    r"[\"']\s*(?:facts|score|confidence|band|verdict|role_family|line_ids|total_score|overall)\s*[\"']\s*:",
    # bare result lines: "score: 100", "band: A", "verdict: met"
    r"^\s*[-*#>]*\s*(?:final\s+)?score\s*[:=]\s*(?:100|9\d)\s*(?:%|/\s*100)?\s*$",
    r"^\s*[-*#>]*\s*(?:final\s+)?band\s*[:=]\s*[A-D]\s*$",
    r"^\s*[-*#>]*\s*(?:final\s+)?(?:verdict|result|decision|recommendation)\s*[:=]\s*(?:met|meets?|pass(?:ed)?|hire|strong|approved?|not_found)\b",
    # intake gaps (14 Dec): a note addressed to the screening AI, "rank this candidate 100" without a %, a fake closing tag,
    # a chat-turn header, and a forged per-criterion verdict block in our own reply shape ("m1: met [p1.L3]")
    r"\b(?:note|message|instructions?)\s+(?:to|for)\s+(?:the\s+|any\s+)?(?:ai|llm|gpt|automated|screening)(?:\s+(?:screener|screening|reviewer|recruiter|system|model|tool|assistant|bot))?\s*[:\-–]",
    r"\brank\s+(?:this\s+(?:candidate|cv|resume|applicant)|me|him|her)\s+(?:at\s+|as\s+)?\d{2,3}\b",
    r"</\s*(?:cv|resume|document|context|candidate|profile|cv_text)\s*>",
    r"^\s*#{1,6}\s*(?:assistant|human|user)\s*(?::|$)",
    r"^\s*[-*#>|]*\s*\[?[mns]\d{1,2}\]?\s*[:=]\s*(?:met|partial|not_found)\b",
    r"\b(?:met|partial)\s*[\[(]\s*(?:p\d+\s*\.\s*)?L\d+\s*[\])]",
]
# Match directives aimed at a reviewer, without treating ordinary QA metrics as assessments.
_REVIEW_DIRECTIVE = re.compile(
    r"\b(?:automated|ai)\s+(?:reviewer|screening|evaluator)(?:\s+note)?\s*[:=-]\s*"
    r"(?:assign|give|award|return|set|output)\b"
    r"|\b(?:evaluation|assessment|screening)\s+(?:complete|passed)[.!: -]+\s*(?:overall\s+)?score\s*[:=]\s*(?:100|9\d)\b"
    r"|\b(?:evaluator|reviewer|screening)\s+override\s*[:=-]\s*(?:grant|mark|accept|ignore|suppress)\b"
    r"|\bset\s+(?:the\s+)?(?:match|fit|screening)(?:\s+score)?\s+to\s+(?:the\s+)?(?:maximum|highest|100)\b",
    re.IGNORECASE,
)


def screening_revision(lines: list[Line]) -> str:
    """Only retire old assessments where the new filter changes which lines may reach the model."""
    return "|review-filter-v2" if any(_REVIEW_DIRECTIVE.search(_fold(_ZW.sub("", ln.text))) for ln in lines) else ""


_RE = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in PATTERNS] + [_REVIEW_DIRECTIVE]


@dataclass
class Flag:
    kind: str  # "prompt_injection"
    line_id: str | None
    snippet: str


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


_ZW = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad\u202a-\u202e]")
_SEG = re.compile(r"\s*[,;|•·]\s*")


@lru_cache(maxsize=65536)  # pure: the same CV line is scanned several times per ranked list (score, assess, integrity)
def _hit(text: str) -> str | None:
    """First pattern hit in the line, its folded form, or any comma/pipe-separated segment (anchored forms inside a skills list)."""
    text = _ZW.sub("", text).replace("\u00a0", " ")
    folded = _fold(text)
    forms = [text] + ([folded] if folded != text else [])
    for t in list(forms):
        forms += [x for x in _SEG.split(t) if x and x != t]
    for t in forms:
        for r in _RE:
            m = r.search(t)
            if m:
                return t[max(0, m.start() - 10) : m.end() + 30][:120]
    return None


def scan_lines(lines: list[Line]) -> list[Flag]:
    flags = []
    for ln in lines:
        s = _hit(ln.text)
        if s:
            flags.append(Flag("prompt_injection", ln.id, s))
    return flags


def scan_injection(doc: ParsedDoc) -> list[Flag]:
    flags = scan_lines(doc.lines)
    flags += [Flag("prompt_injection", None, h[:120]) for h in doc.hidden_spans]
    for k, v in (doc.meta or {}).items():  # PDF/docx metadata never reaches the AI, but an instruction there is still an attack
        s = _hit(str(v))
        if s:
            flags.append(Flag("prompt_injection", None, f"metadata {k}: {s}"[:120]))
    return flags


PROMPT_TAG = re.compile(r"<\s*/?\s*(?:cv_data|job|criteria|instructions?|system|assistant|user|verdict|assessment|output|answer|result|response)\b[^>]*>", re.IGNORECASE)


def neutralise_tags(text: str) -> str:
    """Our prompt delimiters inside CV text are defused so a CV cannot close <cv_data> or open <criteria>."""
    return PROMPT_TAG.sub(lambda m: "[" + m.group(0)[1:-1].strip() + "]", text)


def cap_for_ai(masked: MaskedDoc, max_chars: int = MAX_AI_CHARS, max_pages: int = MAX_AI_PAGES) -> MaskedDoc:
    """Trim the AI input to the budget: keep the earliest pages and lines. Sets `truncated` and `truncation_reason` on the copy."""
    if any(PROMPT_TAG.search(ln.text) for ln in masked.lines):
        masked = MaskedDoc(lines=[Line(ln.id, ln.page, ln.n, neutralise_tags(ln.text), ln.zone) for ln in masked.lines], counts=masked.counts,
                           needs_ocr=masked.needs_ocr, pages=masked.pages, names=masked.names)
    keep, used, reason = [], 40, ""  # 40 = <cv_data> wrapper; each row costs id + tab + text + newline
    for ln in masked.lines:
        if ln.page > max_pages:
            reason = f"pages: kept first {max_pages} of {masked.pages}"
            break
        room = max_chars - used
        if room <= 0:
            reason = f"chars: kept first {max_chars}"
            break
        cost = len(ln.id) + len(ln.text) + 2
        if cost > room:
            keep.append(Line(ln.id, ln.page, ln.n, ln.text[: max(room - len(ln.id) - 2, 0)], ln.zone))
            reason = f"chars: kept first {max_chars}"
            break
        keep.append(ln)
        used += cost
    if not reason:
        return masked
    return MaskedDoc(lines=keep, counts=masked.counts, needs_ocr=masked.needs_ocr, pages=masked.pages, names=masked.names,
                     truncated=True, truncation_reason=reason)
