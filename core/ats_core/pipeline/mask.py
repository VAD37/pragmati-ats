"""Deterministic PII scrubber. Runs before any AI call. Line ids unchanged."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .parse import Line, ParsedDoc

KINDS = ("name", "email", "phone", "id", "url", "address", "salary", "employer")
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
    "principal", "head", "executive", "associate", "administrator", "supervisor", "page",
}
TOKEN_STOP = {"van", "thi", "the", "and", "for", "des", "von"}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# ---- addresses: keyword + the capitalised words / small numbers that follow it (Quận 1, TP. Hồ Chí Minh; Đường Lê Lợi)
ADDR_KW = re.compile(
    r"(?<![\w.])(?:Quận|Huyện|Phường|Xã|Thị\s+xã|Thị\s+trấn|Thành\s+phố|Tỉnh|Đường|Phố|Ngõ|Ngách|Hẻm|Khu\s+phố|Q\.|H\.|P\.|Đ\.|TP\.?|Tp\.?"
    r"|District|Ward|Commune|Province|City|Street|St\.)(?![\w])", re.IGNORECASE)
_ADDR_WORD = re.compile(r"[ \t,.]*([^\W_][\w.]*)")  # never crosses a line break: "City\nJuly 2023" is not an address
DISTRICTS = [
    "Bình Thạnh", "Hoàn Kiếm", "Ninh Kiều", "Cầu Giấy", "Thủ Đức", "Thủ Dầu Một", "Tân Bình", "Gò Vấp", "Phú Nhuận", "Hai Bà Trưng",
    "Đống Đa", "Ba Đình", "Thanh Xuân", "Hà Đông", "Long Biên", "Tây Hồ", "Nam Từ Liêm", "Bắc Từ Liêm", "Hải Châu", "Thanh Khê",
    "Sơn Trà", "Cái Răng", "Bình Tân", "Tân Phú", "Hồ Chí Minh",
]
DISTRICT_RE = re.compile(
    r"(?<![\w])(?:" + "|".join(sorted({r"\s+".join(map(re.escape, v.split())) for d in DISTRICTS for v in (d, fold(d))}, key=len, reverse=True))
    + r")(?![\w])", re.IGNORECASE)


def _mask_address_tail(text: str, counts: dict[str, int]) -> str:
    out, pos = [], 0
    for m in ADDR_KW.finditer(text):
        if m.start() < pos:
            continue
        end, n = m.end(), 0
        while n < 8:
            w = _ADDR_WORD.match(text, end)
            if not w:
                break
            tok = w.group(1)
            cap = tok[0].isupper() or (tok.isdigit() and len(tok) <= 2) or ADDR_KW.fullmatch(tok)
            if not cap:
                break
            end, n = w.end(), n + 1
        if n == 0:
            continue
        out.append(text[pos:m.start()])
        out.append(PLACEHOLDER["address"])
        counts["address"] = counts.get("address", 0) + 1
        pos = end
    out.append(text[pos:])
    return "".join(out)


# ---- employers
_ORG_PREFIX = re.compile(r"(?<![\w])(?:Ngân\s+hàng|Công\s+ty|Tập\s+đoàn)(?:\s+(?:TMCP|CP|TNHH|MTV|Cổ\s+phần|Thương\s+mại))*(?![\w])")
_ORG_AT = re.compile(r"(?:(?<![\w])at|(?<![\w])tại|@)\s+(?=[A-ZĐ])")
_ORG_SUFFIX = {"co", "ltd", "jsc", "llc", "inc", "corp", "corporation", "bank", "company", "group", "plc", "gmbh"}
ORG_GENERIC = {"ngân", "hàng", "tmcp", "bank", "công", "ty", "cp", "tnhh", "mtv", "co", "ltd", "jsc", "inc", "llc", "corp", "group", "tập", "đoàn",
               "cổ", "phần", "thương", "mại", "systems", "pay", "capital", "payments", "company", "the", "and", "of", "for", "pod", "offshore",
               "ngan", "hang", "cong", "tap", "doan"}


CITIES = {"can tho", "viet nam", "vietnam", "ha noi", "hanoi", "da nang", "hai phong", "ho chi minh", "hcm", "hcmc", "binh duong", "remote", "singapore"}


def _titleish(text: str) -> bool:
    """Reads like a job title (whole generic title words), not a company called 'LoanLink'."""
    from . import rules

    return any(w in rules.ROLE_GENERIC for w in fold(text).lower().split())


def _cap_run(text: str, start: int, limit: int = 5) -> str:
    """Capitalised words (with & . -) starting at `start`."""
    out, end, n = [], start, 0
    while n < limit:
        w = re.compile(r"[ \t]*([^\W\d_][\w&.\-]*)").match(text, end)
        if not w or not (w.group(1)[0].isupper()):
            break
        out.append(w.group(1))
        end, n = w.end(), n + 1
    return " ".join(out).rstrip(".,")


def org_candidates(lines: list[Line], extra: list[str] = ()) -> list[str]:
    """Employer names in the CV: role-line orgs from the rules parser, 'at/tại/@ Org', Ngân hàng/Công ty X, 'X Ltd/Bank/JSC', plus config names."""
    from . import rules

    found: list[str] = [e for e in extra if e]
    body = [ln for ln in lines if not ln.zone]
    try:
        facts, _, _ = rules.extract_rules(body)
    except Exception:  # noqa: BLE001  masking must never fail on parser trouble
        facts = []
    for f in facts:
        if f["kind"] == "role" and f["value"].get("org"):
            found.append(f["value"]["org"])
    for ln in body:
        t = ln.text
        for m in _ORG_PREFIX.finditer(t):
            run = _cap_run(t, m.end())
            if run:
                found.append(f"{m.group(0)} {run}")
        for m in _ORG_AT.finditer(t):
            run = _cap_run(t, m.end(), 4)
            if run and not _titleish(run):
                found.append(run)
        for m in re.finditer(r"((?:[A-ZĐ][\w&\-]*\s+){1,3})(Co\.,?\s*Ltd\.?|Ltd\.?|JSC|LLC|Inc\.?|Corp\.?|Bank|Joint\s+Stock\s+Company)(?![\w])", t):
            found.append(f"{m.group(1)}{m.group(2)}")
    # role heading "Title — Org" with a date range on the same or the next two lines
    for i, ln in enumerate(body):
        if not any(rules.RANGE.search(x.text) for x in body[i: i + 3]) or rules.RANGE.search(ln.text):
            continue
        parts = [x.strip(" -–—|:") for x in re.split(r"\s+[-–—|@]\s+", ln.text)]
        if len(parts) >= 2 and _titleish(parts[0]):
            for part in parts[1:]:
                head = re.split(r"\s*\(", part)[0].strip()
                if head and head[0].isupper() and len(head.split()) <= 5 and not re.search(r"\d|/", head) and not _titleish(head) \
                        and sum(w[0].isupper() for w in head.split()) * 2 >= len(head.split()):
                    found.append(head)
                    break
    # "Org (Alias)" aliases, also when the alias wraps over a line break
    pairs = [body[i].text + (" " + body[i + 1].text if i + 1 < len(body) else "") for i in range(len(body))]
    for o in list(found):
        pat = re.compile(r"\s+".join(re.escape(w) for w in o.split()) + r"\s*\(([A-ZĐ][^()\d/]{2,45})\)")
        for t in pairs:
            for m in pat.finditer(t):
                found.append(m.group(1))
    out: list[str] = []
    for o in found:
        for part in re.split(r"\s*[(),]\s*", o):  # 'Org (Alias)' and 'Org, PGD x' -> separate names; wrapped halves of an alias still match as runs
            part = part.strip(" -–—|:.")
            fp = fold(part).lower()
            if (len(part) >= 3 and part not in out and not _titleish(part) and ":" not in part and "present" not in fp
                    and not ADDR_KW.match(part) and fp not in CITIES):
                out.append(part)
    for o in list(out):  # keep only names with a distinctive token (not 'Bank' or 'Ngân hàng' alone)
        if not any(w.lower() not in ORG_GENERIC and len(w) >= 3 for w in o.split()):
            out.remove(o)
    # a bank name like 'Ngân hàng TMCP Sông Hồng' (found whole) must not also hide 'Ngân hàng' elsewhere: only the distinctive tail is masked
    return out


def _org_patterns(orgs: list[str]) -> list[re.Pattern]:
    """Match whole names and, for names wrapped over two lines, any run of their words that includes a distinctive one."""
    pats = []
    full = sorted({r"\s+".join(re.escape(w) for w in v.split()) for o in orgs for v in (o, fold(o))}, key=len, reverse=True)
    if full:
        pats.append(re.compile(r"(?<![\w])(?:" + "|".join(full) + r")(?![\w])", re.IGNORECASE))
    return pats


def _looks_like_name(t: str) -> bool:
    t = t.strip("#* \t")
    words = t.split()
    if not 2 <= len(words) <= 5 or re.search(r"[\d@:/|,()]", t):
        return False
    if any(w.lower().strip(".") in NON_NAME for w in words) or fold(t).lower() in ("so yeu ly lich",):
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


def mask_text(text: str, counts: dict[str, int], name_pats: list[re.Pattern] = (), org_pats: list[re.Pattern] = ()) -> str:
    t = _sub(EMAIL, "email", text, counts)
    t = _sub(URL, "url", t, counts)
    t = _sub(SALARY, "salary", t, counts)
    t = _sub(PHONE_VN, "phone", t, counts)
    t = _sub(PHONE_INTL, "phone", t, counts)
    t = _sub(ID_RUN, "id", t, counts)
    t = _sub(ADDR_LABEL, "address", t, counts)
    t = _sub(ADDR_VN, "address", t, counts)
    t = _sub(ADDR_EN, "address", t, counts)
    t = _mask_address_tail(t, counts)
    t = _sub(DISTRICT_RE, "address", t, counts)
    for p in org_pats:
        t = _sub(p, "employer", t, counts)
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


def _mask_wrapped(out: list[Line], org_pats: list[re.Pattern], counts: dict[str, int]) -> None:
    """An employer name wrapped over two lines ('(Hong' / 'River Bank)'): mask both halves."""
    for i in range(len(out) - 1):
        a, b = out[i], out[i + 1]
        if a.zone or b.zone or not a.text.strip() or not b.text.strip():
            continue
        for p in org_pats:
            for m in p.finditer(a.text + " " + b.text):
                if m.start() < len(a.text) < m.end():
                    cut = len(a.text) + 1
                    a.text = a.text[: m.start()] + PLACEHOLDER["employer"]
                    b.text = PLACEHOLDER["employer"] + b.text[max(0, m.end() - cut):]
                    counts["employer"] += 1
                    break


def mask(doc: ParsedDoc, known_names: list[str] = (), employers: list[str] = ()) -> MaskedDoc:
    meta_name = str((doc.meta or {}).get("author") or "").strip()
    names = find_names(doc.lines, [*known_names, *([meta_name] if _looks_like_name(meta_name) else [])])
    pats = _name_patterns(names)
    org_pats = _org_patterns(org_candidates(doc.lines, list(employers)))
    counts: dict[str, int] = {k: 0 for k in KINDS}
    counts_w = counts
    work = [Line(ln.id, ln.page, ln.n, ln.text, ln.zone) for ln in doc.lines]
    _mask_wrapped(work, org_pats, counts_w)
    out: list[Line] = []
    carry = False  # previous line ended inside a masked address: a short wrapped tail ("Minh") belongs to it
    for ln in work:
        before = counts["address"]
        t = mask_text(ln.text, counts, pats, org_pats)
        if carry and not ln.zone and len(ln.text.split()) <= 3 and not re.search(r"[\d:@]", ln.text) and not ln.text.isupper():
            counts["address"] += 1
            t = PLACEHOLDER["address"]
        carry = counts["address"] > before and ln.text.rstrip().rstrip(",.").split()[-1:] != [] and t.rstrip().endswith(PLACEHOLDER["address"])
        out.append(Line(ln.id, ln.page, ln.n, t, ln.zone))
    return MaskedDoc(lines=out, counts=counts, needs_ocr=doc.needs_ocr, pages=doc.pages, names=names)
