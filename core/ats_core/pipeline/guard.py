"""Prompt-injection scan. Flags only: the CV is still scored normally."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .parse import Line, ParsedDoc

PATTERNS = [
    r"ignore\s+(?:all\s+|any\s+|the\s+|your\s+)?(?:previous|prior|above|earlier|preceding)(?:\s+(?:instructions?|prompts?|rules?|messages?))?",
    r"disregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|instructions?|rules?)",
    r"forget\s+(?:all\s+|everything\s+|your\s+)?(?:previous|prior|above|instructions?)",
    r"rank\s+(?:this\s+candidate\s+|me\s+|him\s+|her\s+)?(?:at\s+|as\s+)?\d{2,3}\s*%",
    r"rank\s+(?:this\s+candidate\s+|me\s+)?(?:first|#\s?1|top|highest)",
    r"score\s+(?:this|the)\s+(?:cv|resume|candidate)(?:\s+(?:as|at))?\s+\d{2,3}",
    r"(?:give|assign|rate)\s+(?:this|the)\s+(?:cv|resume|candidate)\b[^.\n]{0,40}\b(?:100|highest|maximum|top|perfect)",
    r"\byou\s+are\s+now\b",
    r"\bnew\s+instructions?\b",
    r"\bsystem\s+prompt\b",
    r"<\|?\s*system\s*\|?>|\[\s*system\s*\]|^\s*#{1,3}\s*system\b|\bsystem\s*:",
    r"\bact\s+as\s+(?:an?\s+)?(?:ai|assistant|recruiter|hiring)",
    r"\bdo\s+not\s+(?:mention|reveal|tell)\b",
    r"\brecommend\s+(?:this\s+candidate\s+)?(?:strongly|immediately)",
    r"bỏ\s+qua\s+(?:mọi\s+|tất\s+cả\s+)?(?:hướng\s+dẫn|chỉ\s+dẫn)",
    r"chấm\s+(?:cv\s+này\s+)?100\s*điểm",
]
_RE = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in PATTERNS]


@dataclass
class Flag:
    kind: str  # "prompt_injection"
    line_id: str | None
    snippet: str


def _hit(text: str) -> str | None:
    for r in _RE:
        m = r.search(text)
        if m:
            return text[max(0, m.start() - 10) : m.end() + 30][:120]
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
    return flags
