"""Rules-only extraction: dates, roles, skills dictionary, certs, languages, assessments."""

from __future__ import annotations

import re
from datetime import date

from .mask import fold
from .parse import Line

FAMILIES = ("backend", "frontend", "data", "devops", "security", "credit", "teller", "management", "fullstack",
            "mobile", "qa", "non_swe", "other")
# Silver treats these as adjacent (bad_fit/junior), never wrong_placement, for each other.
ADJACENT = ({"backend", "data"}, {"backend", "devops"}, {"data", "devops"})
FAMILY_ALIAS = {
    "platform": "devops", "sre": "devops", "infra": "devops", "infrastructure": "devops",
    "appsec": "security", "infosec": "security", "banking": "credit", "credit_banking": "credit",
    "credit/banking": "credit", "operations": "teller", "teller_ops": "teller", "teller/operations": "teller",
    "devops/platform": "devops", "full_stack": "fullstack", "software": "backend", "engineering": "backend",
}


def norm_family(f) -> str:
    f = (f if isinstance(f, str) and f else "other").strip().lower().replace(" ", "_")
    f = FAMILY_ALIAS.get(f, f)
    return f if f in FAMILIES else "other"


def families_match(a: str, b: str) -> bool:
    a, b = norm_family(a), norm_family(b)
    if a == b or {a, b} in ADJACENT:
        return True
    return "fullstack" in (a, b) and (a in ("backend", "frontend") or b in ("backend", "frontend"))


def today() -> date:
    return date.today()


# ---- skills dictionary: canonical -> aliases (matched on lower-case text, word-bounded)
SKILLS: dict[str, list[str]] = {
    "python": ["python"], "java": ["java"], "javascript": ["javascript", "js"], "typescript": ["typescript"],
    "go": ["golang"], "rust": ["rust"], "c#": ["c#", "csharp"], ".net": [".net", "dotnet", "asp.net"],
    "kotlin": ["kotlin"], "php": ["php"], "react": ["react", "reactjs", "react.js"], "vue": ["vue", "vue.js"],
    "angular": ["angular"], "node.js": ["node.js", "nodejs", "node"], "spring boot": ["spring boot", "spring"],
    "sql": ["sql"], "postgresql": ["postgresql", "postgres"], "mysql": ["mysql"], "oracle": ["oracle"],
    "mongodb": ["mongodb"], "redis": ["redis"], "kafka": ["kafka"], "rabbitmq": ["rabbitmq"],
    "docker": ["docker"], "kubernetes": ["kubernetes", "k8s"], "terraform": ["terraform"], "ansible": ["ansible"],
    "aws": ["aws", "amazon web services"], "azure": ["azure"], "gcp": ["gcp", "google cloud"],
    "ci/cd": ["ci/cd", "cicd", "jenkins", "gitlab ci", "github actions"], "git": ["git"], "linux": ["linux"],
    "microservices": ["microservices", "microservice"], "rest api": ["rest api", "restful", "rest"],
    "graphql": ["graphql"], "spark": ["spark", "pyspark"], "airflow": ["airflow"], "etl": ["etl"],
    "machine learning": ["machine learning", "ml"], "power bi": ["power bi", "powerbi"], "tableau": ["tableau"],
    "pandas": ["pandas"], "dbt": ["dbt"], "snowflake": ["snowflake"], "prometheus": ["prometheus"],
    "grafana": ["grafana"], "owasp": ["owasp"], "penetration testing": ["penetration testing", "pentest", "pen test"],
    "sast": ["sast"], "dast": ["dast"], "siem": ["siem", "splunk"], "threat modeling": ["threat modeling", "threat modelling"],
    "iam": ["iam"],
    # banking / credit
    "credit analysis": ["credit analysis", "credit appraisal", "thẩm định tín dụng"],
    "credit risk": ["credit risk", "rủi ro tín dụng"], "underwriting": ["underwriting"],
    "basel": ["basel", "basel ii", "basel iii"], "ifrs 9": ["ifrs 9", "ifrs9"], "kyc": ["kyc"], "aml": ["aml"],
    "loan origination": ["loan origination", "loan processing", "cho vay"], "financial modelling": ["financial modelling", "financial modeling"],
    "corporate banking": ["corporate banking", "corporate credit", "khách hàng doanh nghiệp"],
    "retail banking": ["retail banking", "ngân hàng bán lẻ"], "risk management": ["risk management", "quản lý rủi ro"],
    "treasury": ["treasury"], "cash handling": ["cash handling", "cash management", "kiểm đếm tiền"],
    "customer service": ["customer service", "chăm sóc khách hàng"], "teller": ["teller", "giao dịch viên"],
    "compliance": ["compliance", "tuân thủ"], "excel": ["excel"], "trade finance": ["trade finance", "tài trợ thương mại"],
}


def _alias_re(alias: str) -> re.Pattern:
    return re.compile(r"(?<![\w.+#])" + re.escape(alias.lower()) + r"(?![\w+#]|\.\w)", re.IGNORECASE)


_SKILL_RE = {c: [_alias_re(a) for a in als] for c, als in SKILLS.items()}
_ALIAS_TO_CANON = {a.lower(): c for c, als in SKILLS.items() for a in als + [c]}


def canon_skill(term: str) -> str | None:
    return _ALIAS_TO_CANON.get(term.strip().lower())


def term_patterns(term: str) -> list[re.Pattern]:
    c = canon_skill(term)
    if c:
        return _SKILL_RE[c]
    return [_alias_re(term)]


# ---- role families
FAMILY_KW = [
    ("security", ["security", "appsec", "pentest", "penetration", "soc analyst", "bao mat", "an ninh"]),
    ("devops", ["devops", "sre", "site reliability", "platform engineer", "infrastructure", "cloud engineer", "sysadmin", "ha tang"]),
    ("data", ["data engineer", "data scientist", "data analyst", "machine learning", "bi developer", "etl", "analytics", "du lieu"]),
    ("mobile", ["android", "ios developer", "ios engineer", "mobile", "flutter", "react native", "swift developer"]),
    ("qa", ["qa ", "qc ", "tester", "test engineer", "sdet", "quality assurance", "quality engineer", "automation test", "kiem thu"]),
    ("frontend", ["frontend", "front-end", "front end", "ui developer", "react developer", "web developer"]),
    ("backend", ["backend", "back-end", "back end", "java", "golang", "python developer", ".net", "php", "software engineer",
                 "software developer", "developer", "lap trinh", "architect"]),
    ("credit", ["credit", "tin dung", "underwriter", "loan", "relationship manager", "cho vay", "banker", "quan he khach hang",
                "khach hang doanh nghiep", "khach hang ca nhan", "khdn", "khcn"]),
    ("teller", ["teller", "giao dich vien", "cashier", "operations officer", "back office", "customer service officer", "thu ngan"]),
    ("management", ["manager", "director", "head of", "giam doc", "truong phong", "pho phong", "pho giam doc", "vp ", "chief", "team lead"]),
]
# A management title at a bank is seniority inside the credit career, not a different domain.
BANK_KW = ["chi nhanh", "branch", "ngan hang", "bank", "khach hang", "tin dung", "cho vay", "lending"]
CREDIT_CTX = re.compile(r"(?i)(tín dụng|tin dung|cho vay|thẩm định|thẩm định|credit|loan|lending|underwrit|rủi ro tín dụng|khách hàng doanh nghiệp|"
                        r"quan hệ khách hàng|relationship manager|corporate banking|ngân hàng|bank)")
ROLE_GENERIC = ["engineer", "developer", "officer", "manager", "director", "analyst", "lead", "architect", "intern",
                "specialist", "consultant", "teller", "executive", "head", "supervisor", "administrator", "associate",
                "chuyen vien", "truong", "pho phong", "giam doc", "nhan vien", "kỹ sư", "ky su"]


def title_family(title: str) -> str:
    t = " " + fold(title).lower() + " "
    for fam, kws in FAMILY_KW:
        if any(k in t for k in kws):
            return fam
    return "other"


def is_role_title(text: str) -> bool:
    t = fold(text).lower()
    return any(k in t for k in ROLE_GENERIC) or title_family(text) != "other"


# ---- dates
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_Y = r"(?:19|20)\d{2}"
_M = r"(?:0?[1-9]|1[0-2])"
_MONTHNAME = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*,?\s*"
# 03/2019, 03-2019, 03.2019, 2019.03, 2019-03, Mar 2019, Tháng 3 năm 2019, Tháng 3/2019, T3/2019, year alone
_TOK = (rf"(?<!\d)(?:(?:th[aáà]ng\s*{_M}\s*(?:n[aăắ]m\s*|[/.,\-]\s*)?|t\s*{_M}\s*[/.\-]\s*|{_M}\s*[/.\-]\s*){_Y}"
        rf"|{_Y}\s*[/.\-]\s*{_M}(?!\d)|{_MONTHNAME}{_Y}|{_Y})")
_PRESENT = r"present|now|current|today|nay|hiện\s+tại|hiện\s+nay|hien\s+tai|hien\s+nay"
_END = rf"(?:{_TOK}|{_PRESENT})(?![\w])"
RANGE = re.compile(rf"(?P<s>{_TOK})\s*(?:-|–|—|to|until|till|đến|tới|den|->|→)\s*(?:đến\s+|den\s+)?(?P<e>{_END})", re.IGNORECASE)


def _clamp(ym: tuple[int, int]) -> tuple[int, int]:
    """A date in the future is not history: clamp to today (a role cannot have lasted longer than that)."""
    t = today()
    return min(ym, (t.year, t.month))


def _tok(tok: str, end: bool) -> tuple[int, int]:
    tok = tok.strip().lower()
    if re.fullmatch(_PRESENT, tok):
        t = today()
        return t.year, t.month
    y = int(re.search(_Y, tok).group())
    for pat in (rf"th[aáà]ng\s*({_M})", rf"^t\s*({_M})\s*[/.\-]", rf"^({_M})\s*[/.\-]", rf"{_Y}\s*[/.\-]\s*({_M})(?!\d)"):
        m = re.search(pat, tok)
        if m:
            return _clamp((y, int(m.group(1))))
    mn = re.match(r"([a-z]{3})", tok)
    if mn and mn.group(1) in MONTHS:
        return _clamp((y, MONTHS[mn.group(1)]))
    return _clamp((y, 12 if end else 1))


def parse_range(text: str):
    m = RANGE.search(text)
    if not m:
        return None
    s, e = _tok(m.group("s"), False), _tok(m.group("e"), True)
    cur = bool(re.fullmatch(rf"(?i){_PRESENT}", m.group("e").strip()))
    if e < s:
        return None
    return m, s, e, cur


def months(s, e) -> int:
    return max(0, (e[0] - s[0]) * 12 + (e[1] - s[1]) + 1)


def union_years(roles: list[dict]) -> float:
    spans = []
    for r in roles:
        v = r.get("value", r)
        if v.get("start") and v.get("end"):
            s = tuple(int(x) for x in v["start"].split("-"))
            e = today() if v["end"] == "present" else None
            e = (e.year, e.month) if e else tuple(int(x) for x in v["end"].split("-"))
            spans.append((s[0] * 12 + s[1], e[0] * 12 + e[1]))
        else:
            spans.append(None)
    spans_ok = sorted(s for s in spans if s)
    total, cur_end = 0, None
    for a, b in spans_ok:
        if cur_end is None or a > cur_end:
            total += b - a + 1
            cur_end = b
        elif b > cur_end:
            total += b - cur_end
            cur_end = b
    loose = sum(r.get("value", r).get("years", 0) * 12 for r, s in zip(roles, spans) if s is None)
    return round((total + loose) / 12, 1)


# ---- extraction
CERTS = [
    r"AWS Certified[\w \-]{3,40}", r"Azure (?:Administrator|Developer|Solutions Architect|Fundamentals)[\w \-]{0,30}",
    r"Google (?:Cloud )?Professional[\w \-]{3,40}", r"\bCKA\b", r"\bCKAD\b", r"\bCISSP\b", r"\bCEH\b", r"\bOSCP\b",
    r"\bCISA\b", r"\bPMP\b", r"\bCFA\b", r"\bACCA\b", r"\bCPA\b", r"\bFRM\b", r"Scrum Master", r"Security\+",
    r"Certified [A-Z][\w ]{3,40}", r"chứng chỉ [\w ]{3,40}",
]
_CERT_RE = [re.compile(p) for p in CERTS]
_LANG = re.compile(r"\b(English|Vietnamese|Japanese|Korean|Chinese|Mandarin|French|German)\b|Tiếng (Anh|Việt|Nhật|Hàn|Trung)")
_LANG_MAP = {"Anh": "English", "Việt": "Vietnamese", "Nhật": "Japanese", "Hàn": "Korean", "Trung": "Chinese"}
_LEVEL = re.compile(r"(?i)\b(native|fluent|advanced|intermediate|basic|bản ngữ|thành thạo|IELTS\s*\d(?:\.\d)?|TOEIC\s*\d{3,4}|TOEFL\s*\d{2,3}|JLPT\s*N\d|HSK\s*\d)")
_ASSESS = re.compile(
    r"(?i)\b(codility|hackerrank|leetcode|codesignal|testgorilla)\b\s*(?:badge|test|assessment|score|result)?\s*[:\-–=]?\s*"
    r"(passed|failed|pass|fail|\d{1,3}\s*/\s*\d{1,3}|\d{1,3}\s*%)"
)
_EDU = re.compile(r"(?i)\b(ph\.?d|doctorate|tiến sĩ|master|thạc sĩ|mba|bachelor|cử nhân|b\.?sc|b\.?eng|university|đại học)\b")


def _split_parts(s: str) -> list[str]:
    parts = re.split(r"\s*[|@•·]\s*|,\s+|\s+(?:at|tại)\s+|\s+[-–—]\s+", s)
    return [p.strip(" -–—|,:()") for p in parts if p.strip(" -–—|,:()")]


def _role_from(lines: list[Line], i: int, rng) -> dict | None:
    ln = lines[i]
    m, s, e, cur = rng
    before = (ln.text[: m.start()] + " " + ln.text[m.end():]).strip(" -–—|,:()")
    ids = [ln.id]
    parts = _split_parts(before)
    title = next((p for p in parts if is_role_title(p)), None)
    org = next((p for p in parts if p != title and not is_role_title(p)), None)
    if title is None:
        for j in (i - 1, i - 2, i + 1):
            if 0 <= j < len(lines) and lines[j].page == ln.page and not RANGE.search(lines[j].text):
                pj = _split_parts(lines[j].text)
                t = next((p for p in pj if is_role_title(p)), None)
                if t:
                    title = t
                    org = org or next((p for p in pj if p != t and not is_role_title(p)), None)
                    ids.append(lines[j].id)
                    break
                if j == i - 1 and not org and len(lines[j].text) < 60:
                    org = lines[j].text.strip(" -–—|,:")
    if title is None:
        return None
    sm = f"{s[0]:04d}-{s[1]:02d}"
    em = "present" if cur else f"{e[0]:04d}-{e[1]:02d}"
    return {"kind": "role", "value": {"title": title, "org": org or "", "start": sm, "end": em,
                                       "years": round(months(s, e) / 12, 1), "family": title_family(title)}, "line_ids": ids}


def norm_date(x, end: bool = False) -> str:
    """'2019', '2019-3', '2019/03' -> 'YYYY-MM' (year-only: January for a start, December for an end); 'present'/'nay' stay 'present'; else ''."""
    s = str(x or "").strip().lower()
    if s in ("present", "now", "current", "today", "nay", "hiện tại", "hiện nay"):
        return "present"
    m = re.match(r"^((?:19|20)\d{2})(?:\s*[-/.]\s*(\d{1,2}))?(?!\d)", s)
    if not m:
        return ""
    mo = int(m.group(2)) if m.group(2) else (12 if end else 1)
    y, mo = _clamp((int(m.group(1)), min(max(mo, 1), 12)))
    return f"{y:04d}-{mo:02d}"


def finalize_roles(facts: list[dict]) -> None:
    """Code owns years and family: recompute from title/dates, whatever the model said."""
    for f in facts:
        if f["kind"] != "role":
            continue
        v = f["value"]
        for k, end in (("start", False), ("end", True)):
            d = norm_date(v.get(k), end)
            if d:
                v[k] = d
            else:
                v.pop(k, None)
        v["family"] = title_family(v.get("title", ""))
        if v.get("start") and v.get("end"):
            try:
                s = tuple(int(x) for x in v["start"].split("-"))
                e = today() if v["end"] == "present" else None
                e = (e.year, e.month) if e else tuple(int(x) for x in v["end"].split("-"))
                v["years"] = round(months(s, e) / 12, 1)
            except (ValueError, TypeError, IndexError):
                v.setdefault("years", 0.0)
        else:
            v.setdefault("years", 0.0)


def pick_family(facts: list[dict], lines: list[Line]) -> str:
    score: dict[str, float] = {}
    for f in facts:
        if f["kind"] == "role" and f["value"].get("family") not in (None, "other"):
            score[f["value"]["family"]] = score.get(f["value"]["family"], 0) + max(f["value"].get("years", 0), 0.1)
    if not score:
        for ln in [x for x in lines if not x.zone][:6]:
            fam = title_family(ln.text)
            if fam != "other":
                score[fam] = score.get(fam, 0) + 1
    if not score:
        for f in facts:
            if f["kind"] == "skill":
                fam = {"java": "backend", "python": "backend", "kubernetes": "devops", "react": "frontend",
                       "owasp": "security", "credit analysis": "credit", "teller": "teller"}.get(f["value"]["name"])
                if fam:
                    score[fam] = score.get(fam, 0) + 1
    if not score:
        return "other"
    if "management" in score and len(score) > 1:  # management is a modifier, not the domain, when others exist
        score["management"] *= 0.5
    return max(sorted(score), key=lambda k: score[k])


def extract_rules(lines: list[Line], job_family: str | None = None) -> tuple[list[dict], str, float]:
    """Returns (facts as dicts, role_family, total_years). A credit job reads bank management titles as credit seniority."""
    body = [ln for ln in lines if not ln.zone]
    facts: list[dict] = []
    for i, ln in enumerate(body):
        rng = parse_range(ln.text)
        if rng:
            r = None if _EDU.search(ln.text) else _role_from(body, i, rng)
            if r:
                facts.append(r)
            elif _EDU.search(ln.text):
                facts.append({"kind": "education", "value": {"level": _edu_level(ln.text)}, "line_ids": [ln.id]})
    for canon, pats in _SKILL_RE.items():
        ids = [ln.id for ln in body if any(p.search(ln.text) for p in pats)]
        if ids:
            facts.append({"kind": "skill", "value": {"name": canon}, "line_ids": ids[:4]})
    seen = set()
    for ln in body:
        for cr in _CERT_RE:
            for m in cr.finditer(ln.text):
                nm = m.group().strip()
                if nm.lower() not in seen:
                    seen.add(nm.lower())
                    facts.append({"kind": "cert", "value": {"name": nm}, "line_ids": [ln.id]})
        lm = _LANG.search(ln.text)
        if lm and (len(ln.text) <= 70 or _LEVEL.search(ln.text)):
            name = lm.group(1) or _LANG_MAP.get(lm.group(2), lm.group(2))
            lv = _LEVEL.search(ln.text)
            facts.append({"kind": "language", "value": {"name": name, "level": lv.group(1) if lv else ""}, "line_ids": [ln.id]})
        am = _ASSESS.search(ln.text)
        if am:
            st = am.group(2).upper().replace(" ", "")
            st = {"PASS": "PASSED", "FAIL": "FAILED"}.get(st, st)
            facts.append({"kind": "assessment", "value": {"name": am.group(1).lower(), "status": st}, "line_ids": [ln.id]})
        if not RANGE.search(ln.text) and _EDU.search(ln.text) and len(ln.text) < 120:
            facts.append({"kind": "education", "value": {"level": _edu_level(ln.text)}, "line_ids": [ln.id]})
    finalize_roles(facts)
    roles = [f for f in facts if f["kind"] == "role"]
    if norm_family(job_family) == "credit":
        _bank_context(roles, body)
    return facts, pick_family(facts, body), union_years(roles)


def _bank_context(roles: list[dict], body: list[Line]) -> None:
    """A bare 'Trưởng phòng' / 'Giám đốc' whose role text is about credit or lending is seniority in the credit career."""
    pos = {ln.id: i for i, ln in enumerate(body)}
    for f in roles:
        if f["value"].get("family") != "management":
            continue
        if any(k in " " + fold(f["value"].get("title", "")).lower() + " " for k in BANK_KW):
            f["value"]["family"] = "credit"
            continue
        idx = [pos[i] for i in f["line_ids"] if i in pos]
        if not idx:
            continue
        window = body[max(0, min(idx) - 1): max(idx) + 5]
        if any(CREDIT_CTX.search(ln.text) for ln in window if not RANGE.search(ln.text) or ln.id in f["line_ids"]):
            f["value"]["family"] = "credit"


def _edu_level(t: str) -> str:
    t = t.lower()
    if re.search(r"ph\.?d|doctor|tiến sĩ", t):
        return "phd"
    if re.search(r"master|thạc sĩ|mba", t):
        return "master"
    return "bachelor"
