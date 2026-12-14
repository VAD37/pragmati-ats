"""Blind profile: two-pass redaction plus a residual PII scan. Plain JSON-safe text only."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

from .extract import Extraction
from .guard import scan_lines
from .mask import NON_NAME, PLACEHOLDER, TOKEN_STOP, find_pii, fold, mask_text
from .parse import ParsedDoc
from .score import Score

GENERIC_EMPLOYER = "Undisclosed Employer"


@dataclass
class BlindProfile:
    payload: dict
    removed: dict[str, int]
    pii_tokens_masked_count: int
    residual_pii_scan: str  # "PASS" | "FAIL"
    employers: list[str] = field(default_factory=list)  # real employer names found (for the final scan)
    names: list[str] = field(default_factory=list)


def _safe(s: str) -> str:
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", s)
    return s.replace("<", "‹").replace(">", "›")


_YEAR = re.compile(r"(?:1[89]|20)\d\d")
_DATE_WORD = {"present", "now", "current", "nay", "hien", "tai", "to", "den"}


def looks_like_dates(s: str) -> bool:
    """True for job date ranges such as '2019 - 2024' or '03/2018 – 06/2021' (not phone numbers)."""
    toks = [t for t in re.split(r"[\s/.\-–—]+", s.strip()) if t]
    if not toks or not any(_YEAR.fullmatch(t) for t in toks):
        return False
    return all(_YEAR.fullmatch(t) or (t.isdigit() and len(t) <= 2) or t.lower() in _DATE_WORD for t in toks)


_ZERO_WIDTH = re.compile("[\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u2064\ufeff]")


def normalise(s: str) -> str:
    """Strip zero-width characters and map any unicode decimal digit to ASCII."""
    s = unicodedata.normalize("NFKC", _ZERO_WIDTH.sub("", s))
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() and not c.isascii() else c for c in s)


def _walk(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _L(text: str):
    from .parse import Line

    return Line(id="x", page=0, n=0, text=text)


def _plain(v: dict) -> dict:
    """Scalars only, short, injection-free: assessment facts never carry free text through."""
    out = {}
    for k, x in v.items():
        if isinstance(x, str):
            if len(x) <= 120 and not scan_lines([_L(x)]):
                out[str(k)] = _safe(x)
        elif isinstance(x, (int, float, bool)) or x is None:
            out[str(k)] = x
    return out


def _employer_map(orgs: list[str], aliases: dict[str, str]) -> dict[str, str]:
    m = {k: v for k, v in aliases.items() if k}
    n = 0
    for org in orgs:
        org = (org or "").strip()
        if org and org.lower() not in {k.lower() for k in m}:
            n += 1
            m[org] = f"{GENERIC_EMPLOYER} {chr(64 + min(n, 26))}"
    return m


def _alias_sub(text: str, emap: dict[str, str]) -> tuple[str, int]:
    n = 0
    for name in sorted(emap, key=len, reverse=True):
        pat = re.compile(r"(?<![\w])" + r"\s+".join(re.escape(w) for w in name.split()) + r"(?![\w])", re.IGNORECASE)
        text, k = pat.subn(emap[name], text)
        n += k
    return text, n


def blind_profile(doc: ParsedDoc, ex: Extraction, sc: Score, employer_aliases: dict[str, str],
                  known_names: list[str] = ()) -> BlindProfile:
    from .mask import _name_patterns, find_names  # same name detector as mask()

    removed: dict[str, int] = {}
    # pass 1: structural strip (header/footer zones, PDF metadata), then deterministic PII regexes
    zone_n = sum(1 for ln in doc.lines if ln.zone)
    inj = {f.line_id for f in scan_lines(doc.lines)}
    hidden = [h.strip() for h in doc.hidden_spans if h.strip()]
    body = [ln for ln in doc.lines if not ln.zone and ln.id not in inj and not any(h[:60] in ln.text for h in hidden)]
    removed["injection_lines"] = len(inj)
    removed["header_footer_lines"] = zone_n
    removed["pdf_meta_fields"] = len(doc.meta)
    names = find_names(doc.lines, list(known_names))
    pats = _name_patterns(names)
    counts: dict[str, int] = {}
    masked_lines = [(ln.id, mask_text(ln.text, counts, pats)) for ln in body]
    for k, v in counts.items():
        removed[k] = v
    # pass 2: employer aliases
    # the AI text has employers masked, so the blind view reads roles and employers from the raw lines
    from . import rules
    from .mask import org_candidates

    raw_facts = rules.extract_rules(body)[0]
    raw_roles = [f for f in raw_facts if f["kind"] == "role"]
    emap = _employer_map([f["value"].get("org", "") for f in raw_roles] + org_candidates(doc.lines), employer_aliases)
    emp_n = 0
    lines_out = []
    for lid, t in masked_lines:
        t, k = _alias_sub(t, emap)
        emp_n += k
        lines_out.append({"id": lid, "text": _safe(t)})
    removed["employers"] = emp_n

    roles = []
    for f in raw_roles:
        v = f["value"]
        org, _ = _alias_sub(v.get("org", ""), emap)
        roles.append({"title": _safe(v.get("title", "")), "employer": _safe(org), "start": v.get("start"),
                      "end": v.get("end"), "years": v.get("years")})
    by_kind = lambda k, key: sorted({_safe(str(f.value.get(key, ""))) for f in ex.facts if f.kind == k and f.value.get(key)})
    payload = {
        "role_family": ex.role_family, "total_years": ex.total_years,
        "score": sc.score, "band": sc.band, "bucket": sc.bucket, "reason": "" if scan_lines([_L(sc.reason)]) else _safe(sc.reason),
        "roles": roles, "skills": by_kind("skill", "name"), "certs": by_kind("cert", "name"),
        "languages": by_kind("language", "name"), "assessments": [_plain(f.value) for f in ex.facts if f.kind == "assessment"],
        "lines": lines_out,
    }
    payload = json.loads(json.dumps(payload))  # JSON-safe by construction
    masked_n = sum(counts.values()) + emp_n
    return BlindProfile(payload, removed, masked_n, residual_pii_scan(payload, names, list(emap)), list(emap), list(names))


_URL_BARE = re.compile(
    r"(?<![\w@.-])(?:www\.|(?:[a-z0-9-]+\.)+(?:com|org|vn|edu|info|biz|xyz)(?![a-z0-9])|(?:[a-z0-9-]+\.)+(?:io|ai|dev|app|me|co|ly)(?=/))[\w./?#=&%~:-]*",
    re.IGNORECASE)
_EMAIL_WORDS = re.compile(r"[\w.+-]+\s+at\s+[\w-]+(?:\s+dot\s+[a-z][\w-]*)+", re.IGNORECASE)
_PHONE_LOOSE = re.compile(r"\+?\d[\d\s().\-–]{7,}\d")
_HOLES = ("[REDACTED]",)


def _phone_left(s: str) -> bool:
    for m in _PHONE_LOOSE.finditer(s):
        if sum(c.isdigit() for c in m.group(0)) >= 9 and not looks_like_dates(m.group(0)):
            return True
    return False


def _word_in(needle: str, low: str) -> bool:
    ws = fold(needle).lower().split()
    return bool(ws) and re.search(r"(?<![\w])" + r"\s+".join(re.escape(w) for w in ws) + r"(?![\w])", low) is not None


def residual_pii_scan(payload: dict, names: list[str] = (), employers: list[str] = ()) -> str:
    """Re-run the full masker detectors plus name, employer, obfuscated email, bare URL and digit checks. FAIL if anything is left."""
    strings = list(_walk(payload))
    blob = "\n".join(strings)
    for ph in (*PLACEHOLDER.values(), *_HOLES):
        blob = blob.replace(ph, " ")
    for raw in strings:
        for s in {raw, normalise(raw)}:
            for ph in _HOLES:
                s = s.replace(ph, " ")
            if any(find_pii(s).values()) or _URL_BARE.search(s) or _EMAIL_WORDS.search(s) or _phone_left(s):
                return "FAIL"
    low = fold(normalise(blob)).lower()
    toks = {t for n in names for t in re.split(r"\s+", n) if len(t) >= 3 and t.lower() not in TOKEN_STOP and t.lower() not in NON_NAME}
    for n in [*names, *toks, *employers]:
        if _word_in(n, low):
            return "FAIL"
    return "PASS"
