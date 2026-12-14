"""Deterministic PII scrubber. Runs before any AI call. Line ids unchanged."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .parse import Line, ParsedDoc

KINDS = ("name", "email", "phone", "id", "url", "address", "salary", "employer", "protected")
PLACEHOLDER = {k: f"[{k.upper()}]" for k in KINDS}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


@dataclass
class MaskedDoc:
    lines: list[Line]
    counts: dict[str, int]
    needs_ocr: bool = False
    pages: int = 1
    names: list[str] = field(default_factory=list)  # names found (never sent to AI)
    truncated: bool = False  # AI input was cut to the budget (guard.cap_for_ai)
    truncation_reason: str = ""


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)[^\s,;)]+"
    r"|(?:[a-z0-9-]+\.)?(?:github|gitlab|bitbucket|linkedin|behance|facebook|twitter|medium|dribbble)\.com(?:/[^\s,;)]*)?"
    r"|\b[a-z0-9-]{3,}\.(?:dev|io|me|vn|com|org|xyz)\b(?:/[^\s,;)]*)?",
    re.IGNORECASE,
)
# obfuscated: "x [at] y dot z", "x(at)y(dot)z", "x@ y . z" (dot glued to the label or spaced on both sides, so "Lead @ Acme. Built" is safe)
_AT = r"(?:@|\s*[\[(\{]\s*at\s*[\])\}])"
_DOT = r"(?:\.|\s+\.\s+|\s*[\[(\{]\s*dot\s*[\])\}]\s*|\s+dot\s+)"
_LOCAL = r"[\w+-]+(?:(?:\.|\s*[\[(\{]\s*dot\s*[\])\}]\s*|\s+dot\s+)[\w+-]+)*"
EMAIL_BARE_AT = re.compile(rf"(?<![\w.+-]){_LOCAL}\s+at\s+[\w-]+(?:\s+dot\s+[a-z][\w-]*)+(?![\w@])", re.IGNORECASE)
EMAIL_OBF = re.compile(rf"(?<![\w.+-]){_LOCAL}{_AT}\s*[\w-]+(?:{_DOT}[a-z][\w-]*)+(?![\w@])", re.IGNORECASE)
PHONE_AREA = re.compile(r"(?<![\w+])(?:\(0\d{1,3}\)[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}|0\d{2,3}[\s.\-]\d{3,4}[\s.\-]\d{3,4})(?!\d)")
PHONE_VN = re.compile(r"(?<![\w+])(?:\+?84|0084|0)[\s.\-]?\(?0?\)?(?:[\s.\-]?\d){9}(?!\d)")
PHONE_INTL = re.compile(r"(?<![\w+])\+\d{1,3}[\s.\-]?\(?\d{1,4}\)?(?:[\s.\-]?\d{2,4}){2,4}(?!\d)")
ID_RUN = re.compile(r"(?<![\d.,/-])\d{9,12}(?![\d.,/-])")
# spaced national ids: 9-digit CMND "025 678 901", 12-digit CCCD "0792 0101 2345" (province code starts with 0, so year lists are safe)
ID_SPACED_CTX = re.compile(
    r"(?i)(\b(?:cmnd|cmt|cccd|căn\s+cước|citizen\s+id|national\s+id|id\s+card|id|số)\b[^\d\n]{0,20})"
    r"(\d{3}(?:[ .-]\d{3}){2,3}|\d{4}(?:[ .-]\d{4}){2})(?![\d])")
ID_SPACED_ZERO = re.compile(r"(?<![\d.,/-])0\d{3}[ .-]\d{4}[ .-]\d{4}(?![\d.,/-])")
# any 9-12 digit id split into 2-4 groups by single spaces, dots or dashes (3-4-5, 4-4-4, 6-6 ...)
ID_GROUPED = re.compile(r"(?<![\w.,/+-])(?=\d{2,6}[ .-]\d)\d{2,6}(?:[ .-]\d{2,6}){1,3}(?![\w])(?![.,]\d)")
PASSPORT = re.compile(r"(?<![\w])[A-Z]\d{7}(?![\w])")  # VN passport: letter + 7 digits
PASSPORT_CTX = re.compile(r"(?i)(\b(?:passport|hộ\s+chiếu|ho\s+chieu)\b[^\w\n]{0,12})([A-Z]?\s?\d(?:\s?\d){6,8})(?![\w])")
CUR = r"(?:USD|VND|VNĐ|VNĐ|đồng|₫|đ|\$)"
SALARY = re.compile(
    rf"(?:\$|USD\s?|VND\s?|VNĐ\s?|₫\s?)\d[\d.,]*(?:\s?(?:k|K|triệu|tr|million|M|tỷ|billion))?\b"
    rf"|\b\d[\d.,]*\s?(?:triệu|million|tỷ|billion)(?:\s?{CUR})?(?:\s?/\s?(?:tháng|month|năm|year))?"
    rf"|\b\d[\d.,]*\s?{CUR}(?:\s?/\s?(?:tháng|month|năm|year))?(?![\w])"
    rf"|(?<![\w.,])\d+(?:[.,]\d+)?\s?tr(?![\w])"
    rf"|(?<![\w.,])\d+(?:[.,]\d+)?\s?k\s?(?:{CUR}|(?=\s?/\s?(?:month|tháng|mo|năm|year|yr)))(?:\s?/\s?(?:tháng|month|mo|năm|year|yr))?(?![\w])",
    re.IGNORECASE,
)
ADDR_LABEL = re.compile(
    r"(?i)\b(?:address|địa chỉ|dia chi|add|residence|nơi ở|noi o|quê quán|que quan|nguyên quán|nguyen quan|thường trú|thuong tru|tạm trú|tam tru|"
    r"hộ khẩu|ho khau|nơi sinh|noi sinh|hiện ở|hien o|place of birth|hometown)\s*[:\-–]\s*.+"
    r"|\b(?:hiện ngụ tại|hien ngu tai|cư trú tại|cu tru tai|thường trú tại|thuong tru tai|tạm trú tại|tam tru tai|residing at|lives at|living at)\s+.+")
ADDR_VN = re.compile(
    r"(?i)(?:số\s*)?\d+[a-z]?(?:[/-]\d+)*\s*,?\s*(?:đường|duong|đ\.|phố|ngõ|ngách|hẻm|hem|tổ|khu phố|thôn|xóm)\b.*"
)
STREETS = [
    "Trần Phú", "Lê Lợi", "Nguyễn Huệ", "Lê Duẩn", "Hai Bà Trưng", "Điện Biên Phủ", "Nguyễn Trãi", "Lý Thường Kiệt", "Trần Hưng Đạo",
    "Pasteur", "Võ Văn Tần", "Hoàng Diệu", "Nam Kỳ Khởi Nghĩa", "Cách Mạng Tháng Tám", "Phan Chu Trinh", "Quang Trung", "Láng Hạ",
    "Giải Phóng", "Tôn Đức Thắng", "Nguyễn Thị Minh Khai", "Lê Thánh Tôn", "Pháp Vân", "Xã Đàn", "Trường Chinh", "Phạm Văn Đồng",
    "Hoàng Quốc Việt", "Kim Mã", "Thái Hà", "Nguyễn Văn Linh", "Bạch Đằng", "Hùng Vương", "Lê Văn Sỹ", "Cộng Hòa", "Âu Cơ",
]
SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Trương"]


def _alt(words: list[str]) -> str:
    return "|".join(sorted({r"\s+".join(map(re.escape, v.split())) for w in words for v in (w, fold(w))}, key=len, reverse=True))


# "56A Trần Phú": house number + a known street name, or number + surname + 1-2 capitalised words
ADDR_STREET = re.compile(
    r"(?<![\w/.,-])\d{1,4}[A-Za-z]?(?:/\d+)*\s*,?\s+(?:(?:" + _alt(STREETS) + r")(?![\w])"
    r"|(?:" + _alt(SURNAMES) + r")\s+[A-ZĐ][^\W\d_]+(?:\s+[A-ZĐ][^\W\d_]+)?(?![\w]))", re.IGNORECASE)
ADDR_EN = re.compile(
    r"\b\d{1,4}[A-Za-z]?(?:/\d+)*\s+(?:[^\W\d_]+\s+){1,4}(?:Street|St|Road|Rd|Avenue|Ave|Lane|Boulevard|Blvd)\b\.?.*"
)
NAME_LABEL = re.compile(r"(?i)^\s*(?:full\s*name|name|họ\s*và\s*tên|họ\s*tên|ho\s*va\s*ten|ho\s*ten|tên|candidate)\s*[:\-–]\s*(.+?)\s*$")

NON_NAME = {
    "cv", "resume", "curriculum", "vitae", "profile", "summary", "experience", "education", "skills",
    "developer", "engineer", "officer", "manager", "analyst", "director", "architect", "specialist",
    "teller", "senior", "junior", "lead", "intern", "consultant", "banking", "bank", "credit", "software",
    "data", "backend", "frontend", "devops", "security", "contact", "objective", "personal", "information",
    "principal", "head", "executive", "associate", "administrator", "supervisor", "page",
    "dev", "full", "stack", "fullstack", "tester", "product", "owner", "scrum", "master", "mobile", "cloud", "machine", "learning", "ai", "ml",
    "projects", "project", "languages", "certifications", "certificates", "references", "referees", "interests", "hobbies", "awards", "reference",
    "work", "history", "employment", "qualifications", "achievements", "technical", "professional", "career", "about", "me", "technologies",
    "applicant", "application", "letter", "cover", "dear", "hiring", "team", "company", "department",
    "kinh", "nghiệm", "học", "vấn", "kỹ", "năng", "mục", "tiêu", "sở", "thích", "dự", "án", "chứng", "chỉ", "lịch", "sơ", "yếu",
}
TOKEN_STOP = {"van", "thi", "the", "and", "for", "des", "von"}


# ---- addresses: keyword + the capitalised words / small numbers that follow it (Quận 1, TP. Hồ Chí Minh; Đường Lê Lợi)
ADDR_KW = re.compile(
    r"(?<![\w.])(?:Quận|Huyện|Phường|Xã|Thị\s+xã|Thị\s+trấn|Thành\s+phố|Tỉnh|Đường|Phố|Ngõ|Ngách|Hẻm|Khu\s+phố|Q\.|H\.|P\.|Đ\.|TP\.?|Tp\.?"
    r"|Quan|Huyen|Phuong|Duong|Thanh\s+pho|Tinh|Khu\s+pho"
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


def rules_alias() -> dict:
    from . import rules

    return rules._ALIAS_TO_CANON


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
        if w.group(1).endswith(".") and w.group(1).lower() not in ("co.", "ltd.", "corp.", "inc.", "jsc.", "tp.", "tmcp."):
            break  # sentence end: "at Acme. Built payment APIs"
    return " ".join(out).rstrip(".,")


EVENT_WORD = re.compile(r"(?:[a-z]Con|Conf|DevFest|Summit|Meetup|Hackathon|Conference|Expo|Webinar|Workshop|Bootcamp|Devoxx|JSConf|Defcon|BlackHat)\b|re:Invent|I/O\b")
EVENT_AFTER = re.compile(r"\s*(?:re:Invent|Summit|Conference|Meetup|Hackathon|Expo|Day|Days|Tour|Community|Dev\s?Day)\b", re.IGNORECASE)
SHORT_STOP = {"global", "digital", "smart", "first", "new", "tech", "open", "data", "cloud", "vietnam", "viet", "saigon", "hanoi", "asia", "pacific",
              "national", "united", "international", "advanced", "creative", "future", "bright", "green", "blue", "red", "star", "sun", "one", "net", "web",
              "soft", "software", "systems", "solutions", "services", "labs", "studio", "group", "capital", "finance", "financial", "trust", "alpha", "beta"}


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
            if run and EVENT_AFTER.match(t, m.end() + len(run)):
                continue  # "at AWS re:Invent" is an event, not an employer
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
    out = [o for o in out if not EVENT_WORD.search(o)]
    for o in list(out):  # short form: 'Sapphire Bank' / 'Cobalt Tech Co., Ltd' also appears as 'Sapphire' / 'Cobalt Tech'
        toks = [w for w in re.split(r"[\s,]+", o) if w]
        core = [w for w in toks if w.lower().strip(".") not in ORG_GENERIC]
        if core and len(core) < len(toks):
            short = " ".join(core)
            if short not in out and short.lower() not in SHORT_STOP and fold(short).lower() not in CITIES:
                out.append(short)
        if len(core) >= 2 and core[0].lower() not in SHORT_STOP and len(core[0]) >= 4 and core[0] not in out and fold(core[0]).lower() not in CITIES \
                and core[0].lower() not in rules_alias():
            out.append(core[0])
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
    if any(w.lower().strip(".") in NON_NAME or fold(w).lower().strip(".") in NON_NAME for w in words) or fold(t).lower() in ("so yeu ly lich",):
        return False
    from . import rules

    if any(w.lower().strip(".") in rules._ALIAS_TO_CANON for w in words) or t.lower() in rules._ALIAS_TO_CANON:
        return False
    return all(w[0].isalpha() and (w[0].isupper() or t.isupper()) for w in words)


INTRO = re.compile(
    r"(?:(?i:\b(?:i\s+am|i'm|my\s+name\s+is|call\s+me|this\s+is|tôi\s+là|mình\s+là|em\s+là|tên\s+(?:tôi|mình|em)\s+là)\s+))"
    r"([A-ZĐ][^\W\d_]+(?:\s+[A-ZĐ][^\W\d_]+){0,3})")


GREETING = re.compile(r"(?:(?i:hi|hello|hey|xin chào|chào)[,!\s]+(?:(?i:there|everyone|all)[,!\s]+)?)([A-ZĐ][^\W\d_]{2,})\b(?!\s+[A-ZĐ])")


def _intro_names(lines: list[Line]) -> list[str]:
    """'Hello, I am Trinh': a name introduced in the first lines; skills, titles and plain words are not names."""
    from . import rules

    out = []
    for ln in [x for x in lines if not x.zone][:6]:
        g = GREETING.match(ln.text)
        if g and g.group(1).lower() not in NON_NAME and g.group(1).lower() not in rules._ALIAS_TO_CANON and g.group(1).lower() not in INTRO_STOP:
            out.append(g.group(1))
        for m in INTRO.finditer(ln.text):
            words = []
            for w in m.group(1).split():
                if w.lower() in NON_NAME or w.lower() in rules._ALIAS_TO_CANON or fold(w).lower() in rules._ALIAS_TO_CANON or w.lower() in INTRO_STOP:
                    break
                words.append(w)
            if words:
                out.append(" ".join(words))
    return out


INTRO_STOP = {"looking", "seeking", "passionate", "experienced", "responsible", "currently", "also", "happy", "excited", "proud", "open", "available", "based", "writing", "applying"}


_HONOR = r"(?:Mr|Mrs|Ms|Miss|Dr|Prof|Eng|Anh|Chị|Ông|Bà|Cô|Chú|Thầy)\.?"
CLOSING = re.compile(r"(?i)^\s*(?:best|kind|warm|many)?\s*(?:regards|wishes|thanks|thank you|sincerely|yours(?:\s+(?:sincerely|faithfully|truly))?|respectfully|cheers|trân trọng|thân ái|trân trọng cảm ơn|signed|signature|ký tên|chữ ký)\s*[,.!:\-–]*\s*(.*)$")
DECLARE = re.compile(r"\bI,\s+((?:[A-ZĐ][^\W\d_]+\s+){1,4}[A-ZĐ][^\W\d_]+)\s*,")
REF_HEAD = re.compile(r"(?i)^\s*(?:references?|referees?|reference contacts?|người\s+tham\s+chiếu|nguoi\s+tham\s+chieu|người\s+giới\s+thiệu|nguoi\s+gioi\s+thieu|người\s+bảo\s+lãnh)\s*[:\-–]?\s*$")
SECTION_HEAD = re.compile(r"(?i)^\s*(?:experience|education|skills|projects?|languages?|certifications?|summary|profile|interests|awards|objective|work history|kinh nghiệm|học vấn|kỹ năng|dự án)\s*:?\s*$")
REFERRED = re.compile(
    rf"(?i:(?:referred\s+by|reference\s+from|recommended\s+by|giới\s+thiệu\s+bởi|được\s+giới\s+thiệu\s+bởi|referee|reference)\s*[:\-–]?\s*)(?:{_HONOR}\s+)?"
    r"((?:[A-ZĐ][^\W\d_]+\s+){1,3}[A-ZĐ][^\W\d_]+)")
_SECTION_WORDS = {"experience", "education", "skills", "summary", "profile", "projects", "languages", "interests", "objective", "contact", "certifications", "awards"}


def _clean_name(t: str) -> str:
    return re.sub(rf"^(?:{_HONOR})\s+", "", t.strip("#* \t|:,;.")).strip()


def find_names(lines: list[Line], known: list[str] = ()) -> list[str]:
    """Every name-like candidate: labelled, self-introduced, the top lines, signature/closing, 'I, X,', referees."""
    from . import rules

    names = [n.strip() for n in known if n and n.strip()]
    for ln in lines:
        m = NAME_LABEL.match(ln.text)
        if m and 1 <= len(m.group(1).split()) <= 6:
            names.append(m.group(1).strip())
        for m in DECLARE.finditer(ln.text):
            names.append(m.group(1))
        for m in REFERRED.finditer(ln.text):
            names.append(_clean_name(m.group(1)))
    names += _intro_names(lines)
    body = [ln for ln in lines if ln.zone == ""] or lines
    for ln in body[:6]:
        t = ln.text.strip("#* \t")
        if _looks_like_name(t):
            names.append(t)
        elif re.fullmatch(r"[^\W\d_]{3,}", t) and (t[0].isupper() or t.isupper()) and fold(t).lower() not in _SECTION_WORDS \
                and t.lower() not in NON_NAME and t.lower() not in rules._ALIAS_TO_CANON and ln is not body[0]:
            names.append(t)  # a surname or given name alone on a line near the top
        elif re.fullmatch(r"[^\W\d_]{3,}", t) and ln is body[0] and t.isupper() and fold(t).lower() not in _SECTION_WORDS \
                and t.lower() not in NON_NAME and t.lower() not in rules._ALIAS_TO_CANON:
            names.append(t.title())
    for i, ln in enumerate(body):
        m = CLOSING.match(ln.text)
        if not m:
            continue
        rest = _clean_name(m.group(1))
        cand = rest if rest else (_clean_name(body[i + 1].text) if i + 1 < len(body) else "")
        if cand and (_looks_like_name(cand) or re.fullmatch(r"[A-ZĐ][^\W\d_]{2,}", cand)):
            names.append(cand)
    for i, ln in enumerate(body):  # referees: the lines under a References heading
        if REF_HEAD.match(ln.text):
            for x in body[i + 1: i + 9]:
                if SECTION_HEAD.match(x.text):
                    break
                seg = _clean_name(re.split(r"\s*[-–—|,(:/@]\s*|\s{2,}", x.text.strip("•*- \t"))[0])
                if _looks_like_name(seg) or (re.fullmatch(r"(?:[A-ZĐ][^\W\d_]+\s+){1,3}[A-ZĐ][^\W\d_]+", seg) and seg.split()[0].lower() not in NON_NAME):
                    names.append(seg)
    return list(dict.fromkeys(n for n in names if n))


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
    long_toks = [t for t in sorted(set(toks), key=len, reverse=True) if len(t) >= 6]
    if long_toks:  # handles that embed the name: trinh_dev92, nguyen.hung1994
        out.append(re.compile(r"(?<![\w])(?=[\w.\-]*[\d_])[\w.\-]*?(?:" + "|".join(long_toks) + r")[\w.\-]*(?![\w])", re.IGNORECASE))
    return out


def _sub(pat: re.Pattern, kind: str, text: str, counts: dict[str, int]) -> str:
    def rep(m: re.Match) -> str:
        counts[kind] = counts.get(kind, 0) + 1
        return PLACEHOLDER[kind]

    return pat.sub(rep, text)


def _grouped_id_ok(m: re.Match) -> bool:
    groups = re.split(r"[ .-]", m.group(0))
    if not 9 <= sum(map(len, groups)) <= 12:
        return False
    if all(len(g) == 4 and g[:2] in ("19", "20") for g in groups):  # year lists
        return False
    return not (len(groups) == 4 and "." in m.group(0) and all(int(g) <= 255 for g in groups))  # IPv4


def _sub_grouped_id(text: str, counts: dict[str, int], min_groups: int = 2) -> str:
    def rep(m: re.Match) -> str:
        if not _grouped_id_ok(m) or len(re.split(r"[ .-]", m.group(0))) < min_groups:
            return m.group(0)
        counts["id"] = counts.get("id", 0) + 1
        return PLACEHOLDER["id"]

    return ID_GROUPED.sub(rep, text)


def _sub_ctx(pat: re.Pattern, kind: str, text: str, counts: dict[str, int]) -> str:
    """Keep group 1 (the label), mask group 2."""
    def rep(m: re.Match) -> str:
        counts[kind] = counts.get(kind, 0) + 1
        return m.group(1) + PLACEHOLDER[kind]

    return pat.sub(rep, text)


_ZW = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad\u202a-\u202e]")


def normalise(text: str) -> str:
    """Zero-width characters out, any Unicode decimal digit (Arabic-Indic, fullwidth, ...) to ASCII, before every detector."""
    t = _ZW.sub("", text)
    if t.isascii():
        return t
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.decimal(c, None) is not None else c for c in t)


_DW_EN = r"zero|oh|one|two|three|four|five|six|seven|eight|nine"
_DW_VI = r"không|khong|một|mot|hai|ba|bốn|bon|năm|nam|sáu|sau|bảy|bay|tám|tam|chín|chin|linh"
DIGIT_WORDS = re.compile(rf"(?<![\w])(?:(?:{_DW_EN}|{_DW_VI})(?:[\s,.\-]+|(?![\w]))){{8,}}", re.IGNORECASE)
CHAT = re.compile(r"(?i)(\b(?:skype|slack|telegram|zalo|discord|wechat|whatsapp|viber|kakao(?:talk)?|line|signal|messenger)(?:\s+(?:id|handle|username|name))?\s*[:\-–]\s*)@?([^\s,;|]+)")
SHORTLINK = re.compile(
    r"(?<![\w@.-])(?:t\.me|fb\.me|m\.me|wa\.me|bit\.ly|goo\.gl|tinyurl\.com|lnkd\.in|zalo\.me|linktr\.ee|youtu\.be|ow\.ly|is\.gd|rb\.gy|tiny\.cc|s\.id)(?:/[^\s,;)]*)?", re.IGNORECASE)
GENERIC_DOMAIN = re.compile(
    r"(?<![\w@.-])(?:[a-z0-9][a-z0-9-]*\.)+(?:com|org|io|dev|me|vn|co|app|ai|xyz|info|biz|site|online|tech|us|uk|sg|jp|kr|fm|ly|page|link|so|club|cloud|store|blog|work|space|website|pro|asia|edu|gov)"
    r"(?![\w-])(?:/[^\s,;)]*)?")


# ---- protected attributes (age, gender, marital status, ethnicity, religion, nationality, health): never reach the AI
PROT_LABELS = [
    "date of birth", "birth date", "birthday", "d.o.b", "dob", "born", "age", "ngày sinh", "sinh ngày", "năm sinh", "ngày tháng năm sinh", "tuổi",
    "gender", "sex", "giới tính", "marital status", "marital", "marriage status", "tình trạng hôn nhân", "hôn nhân", "tình trạng gia đình",
    "children", "kids", "dependents", "số con", "con cái", "ethnicity", "ethnic group", "race", "dân tộc", "religion", "tôn giáo",
    "nationality", "citizenship", "quốc tịch", "health", "health status", "sức khỏe", "sức khoẻ", "tình trạng sức khỏe", "disability", "khuyết tật",
    "height", "weight", "chiều cao", "cân nặng", "photo", "ảnh thẻ",
]
_PL = r"(?:" + "|".join(sorted({r"\s+".join(map(re.escape, v.split())) for w in PROT_LABELS for v in (w, fold(w))}, key=len, reverse=True)) + r")"
PROT_KV = re.compile(
    rf"(?<![\w]){_PL}(?![\w])\s*(?:[:]\s*|\s[\-–]\s+|\s+(?=\d))(?:(?!\s*,?\s*{_PL}(?![\w])\s*[:\-–])[^|·•;\n]){{0,80}}", re.IGNORECASE)
PROT_INLINE = re.compile(
    r"(?<![\w])(?:\d{2}\s*(?:years?\s*old|y/?o|tuổi|tuoi)|aged?\s*\d{2}|tuổi\s*\d{2}|(?:born|sinh)\s+(?:in|năm|vào)?\s*(?:\d{1,2}[/.\-]){0,2}(?:19|20)\d{2})(?![\w])",
    re.IGNORECASE)
PROT_SEGMENT = re.compile(
    r"(?i)(?:male|female|nam|nữ|nu|man|woman|married|single|divorced|widowed|đã\s+kết\s+hôn|da\s+ket\s+hon|độc\s+thân|doc\s+than|đã\s+lập\s+gia\s+đình|"
    r"kinh|buddhist|catholic|christian|muslim|phật\s+giáo|công\s+giáo|không\s+tôn\s+giáo|vietnamese\s+national|quốc\s+tịch\s+việt\s+nam)")


def _mask_protected(t: str, counts: dict[str, int]) -> str:
    t = _sub(PROT_KV, "protected", t, counts)
    t = _sub(PROT_INLINE, "protected", t, counts)
    parts = re.split(r"(\s*[|·•]\s*)", t)
    for i in range(0, len(parts), 2):
        if PROT_SEGMENT.fullmatch(parts[i].strip()):
            parts[i] = PLACEHOLDER["protected"]
            counts["protected"] += 1
    return "".join(parts)


def mask_text(text: str, counts: dict[str, int], name_pats: list[re.Pattern] = (), org_pats: list[re.Pattern] = ()) -> str:
    t = normalise(text)
    t = _mask_protected(t, counts)
    t = _sub(EMAIL_OBF, "email", t, counts)
    t = _sub(EMAIL_BARE_AT, "email", t, counts)
    t = _sub(EMAIL, "email", t, counts)
    t = _sub_ctx(CHAT, "url", t, counts)
    t = _sub(SHORTLINK, "url", t, counts)
    t = _sub(URL, "url", t, counts)
    t = _sub(GENERIC_DOMAIN, "url", t, counts)
    t = _sub(DIGIT_WORDS, "phone", t, counts)
    t = _sub_grouped_id(t, counts, 4)  # four groups are never a phone: take them before the phone patterns cut them
    t = _sub(SALARY, "salary", t, counts)
    t = _sub(PHONE_VN, "phone", t, counts)
    t = _sub(PHONE_AREA, "phone", t, counts)
    t = _sub(PHONE_INTL, "phone", t, counts)
    t = _sub(ID_RUN, "id", t, counts)
    t = _sub_ctx(ID_SPACED_CTX, "id", t, counts)
    t = _sub_ctx(PASSPORT_CTX, "id", t, counts)
    t = _sub(ID_SPACED_ZERO, "id", t, counts)
    t = _sub_grouped_id(t, counts)
    t = _sub(PASSPORT, "id", t, counts)
    t = _sub(ADDR_LABEL, "address", t, counts)
    t = _sub(ADDR_VN, "address", t, counts)
    t = _sub(ADDR_EN, "address", t, counts)
    t = _sub(ADDR_STREET, "address", t, counts)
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
