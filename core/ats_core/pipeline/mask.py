"""Deterministic PII scrubber. Runs before any AI call. Line ids unchanged."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .parse import Line, ParsedDoc

KINDS = ("name", "email", "phone", "id", "url", "address", "salary")
PLACEHOLDER = {k: f"[{k.upper()}]" for k in KINDS}


@dataclass
class MaskedDoc:
    lines: list[Line]
    counts: dict[str, int]
    needs_ocr: bool = False
    pages: int = 1
    names: list[str] = field(default_factory=list)  # names found (never sent to AI)


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)[^\s,;)]+"
    r"|(?:[a-z0-9-]+\.)?(?:github|gitlab|bitbucket|linkedin|behance|facebook|twitter|medium|dribbble)\.com(?:/[^\s,;)]*)?"
    r"|\b[a-z0-9-]{3,}\.(?:dev|io|me|vn|com|org|xyz)\b(?:/[^\s,;)]*)?",
    re.IGNORECASE,
)
PHONE_VN = re.compile(r"(?<![\w+])(?:\+?84|0084|0)[\s.\-]?\(?0?\)?(?:[\s.\-]?\d){9}(?!\d)")
PHONE_INTL = re.compile(r"(?<![\w+])\+\d{1,3}[\s.\-]?\(?\d{1,4}\)?(?:[\s.\-]?\d{2,4}){2,4}(?!\d)")
ID_RUN = re.compile(r"(?<![\d.,/-])\d{9,12}(?![\d.,/-])")
CUR = r"(?:USD|VND|VNĐ|VNĐ|đồng|₫|đ|\$)"
SALARY = re.compile(
    rf"(?:\$|USD\s?|VND\s?|VNĐ\s?|₫\s?)\d[\d.,]*(?:\s?(?:k|K|triệu|tr|million|M|tỷ|billion))?\b"
    rf"|\b\d[\d.,]*\s?(?:triệu|million|tỷ|billion)(?:\s?{CUR})?(?:\s?/\s?(?:tháng|month|năm|year))?"
    rf"|\b\d[\d.,]*\s?{CUR}(?:\s?/\s?(?:tháng|month|năm|year))?(?![\w])",
    re.IGNORECASE,
)
ADDR_LABEL = re.compile(r"(?i)\b(?:address|địa chỉ|add|residence|nơi ở)\s*[:\-–]\s*.+")
ADDR_VN = re.compile(
    r"(?i)(?:số\s*)?\d+[a-z]?(?:[/-]\d+)*\s*,?\s*(?:đường|đ\.|phố|ngõ|ngách|hẻm|tổ|khu phố|thôn|xóm)\b.*"
)
ADDR_EN = re.compile(
    r"\b\d{1,4}[A-Za-z]?(?:/\d+)*\s+(?:[^\W\d_]+\s+){1,4}(?:Street|St|Road|Rd|Avenue|Ave|Lane|Boulevard|Blvd)\b\.?.*"
)
NAME_LABEL = re.compile(r"(?i)^\s*(?:full\s*name|name|họ\s*và\s*tên|họ\s*tên|tên|candidate)\s*[:\-–]\s*(.+?)\s*$")

NON_NAME = {
    "cv", "resume", "curriculum", "vitae", "profile", "summary", "experience", "education", "skills",
    "developer", "engineer", "officer", "manager", "analyst", "director", "architect", "specialist",
    "teller", "senior", "junior", "lead", "intern", "consultant", "banking", "bank", "credit", "software",
    "data", "backend", "frontend", "devops", "security", "contact", "objective", "personal", "information",
    "principal", "head", "executive", "associate", "administrator", "supervisor", "page", "sơ", "yếu", "lý", "lịch",
}
TOKEN_STOP = {"van", "thi", "the", "and", "for", "des", "von"}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _looks_like_name(t: str) -> bool:
    t = t.strip("#* \t")
    words = t.split()
    if not 2 <= len(words) <= 5 or re.search(r"[\d@:/|,()]", t):
        return False
    if any(w.lower().strip(".") in NON_NAME for w in words):
        return False
    return all(w[0].isalpha() and (w[0].isupper() or t.isupper()) for w in words)


def find_names(lines: list[Line], known: list[str] = ()) -> list[str]:
    names = [n.strip() for n in known if n and n.strip()]
    for ln in lines:
        m = NAME_LABEL.match(ln.text)
        if m and 1 <= len(m.group(1).split()) <= 6:
            names.append(m.group(1).strip())
    body = [ln for ln in lines if ln.zone == ""][:4] or lines[:4]
    for ln in body:
        if _looks_like_name(ln.text):
            names.append(ln.text.strip("#* \t"))
            break
    return list(dict.fromkeys(names))


def _name_patterns(names: list[str]) -> list[re.Pattern]:
    full, toks = [], []
    for n in names:
        for v in {n, fold(n)}:
            full.append(r"\s+".join(re.escape(w) for w in v.split()))
        for w in set(n.split()) | set(fold(n).split()):
            if len(w) >= 3 and w.lower() not in TOKEN_STOP and w.lower() not in NON_NAME:
                toks.append(re.escape(w))
    out = []
    for group in (sorted(set(full), key=len, reverse=True), sorted(set(toks), key=len, reverse=True)):
        if group:
            out.append(re.compile(r"(?<![\w])(?:" + "|".join(group) + r")(?![\w])", re.IGNORECASE))
    return out


def _sub(pat: re.Pattern, kind: str, text: str, counts: dict[str, int]) -> str:
    def rep(m: re.Match) -> str:
        counts[kind] = counts.get(kind, 0) + 1
        return PLACEHOLDER[kind]

    return pat.sub(rep, text)


def mask_text(text: str, counts: dict[str, int], name_pats: list[re.Pattern] = ()) -> str:
    t = _sub(EMAIL, "email", text, counts)
    t = _sub(URL, "url", t, counts)
    t = _sub(SALARY, "salary", t, counts)
    t = _sub(PHONE_VN, "phone", t, counts)
    t = _sub(PHONE_INTL, "phone", t, counts)
    t = _sub(ID_RUN, "id", t, counts)
    t = _sub(ADDR_LABEL, "address", t, counts)
    t = _sub(ADDR_VN, "address", t, counts)
    t = _sub(ADDR_EN, "address", t, counts)
    for p in name_pats:
        t = _sub(p, "name", t, counts)
    return t


def find_pii(text: str) -> dict[str, int]:
    """Detector pass used by the residual scan: what PII is still visible in `text`."""
    scrubbed = text
    for ph in PLACEHOLDER.values():
        scrubbed = scrubbed.replace(ph, " ")
    counts: dict[str, int] = {}
    mask_text(scrubbed, counts)
    return counts


def mask(doc: ParsedDoc, known_names: list[str] = ()) -> MaskedDoc:
    names = find_names(doc.lines, list(known_names))
    pats = _name_patterns(names)
    counts: dict[str, int] = {k: 0 for k in KINDS}
    out = [Line(ln.id, ln.page, ln.n, mask_text(ln.text, counts, pats), ln.zone) for ln in doc.lines]
    return MaskedDoc(lines=out, counts=counts, needs_ocr=doc.needs_ocr, pages=doc.pages, names=names)
