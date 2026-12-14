"""Blind profile: two-pass redaction plus a residual PII scan. Plain JSON-safe text only."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .extract import Extraction
from .mask import PLACEHOLDER, find_pii, fold, mask_text
from .parse import ParsedDoc
from .score import Score

GENERIC_EMPLOYER = "Undisclosed Employer"


@dataclass
class BlindProfile:
    payload: dict
    removed: dict[str, int]
    pii_tokens_masked_count: int
    residual_pii_scan: str  # "PASS" | "FAIL"


def _safe(s: str) -> str:
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", s)
    return s.replace("<", "‹").replace(">", "›")


def _walk(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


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
    body = [ln for ln in doc.lines if not ln.zone]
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
        "score": sc.score, "band": sc.band, "bucket": sc.bucket, "reason": _safe(sc.reason),
        "roles": roles, "skills": by_kind("skill", "name"), "certs": by_kind("cert", "name"),
        "languages": by_kind("language", "name"), "assessments": [dict(f.value) for f in ex.facts if f.kind == "assessment"],
        "lines": lines_out,
    }
    payload = json.loads(json.dumps(payload))  # JSON-safe by construction
    masked_n = sum(counts.values()) + emp_n
    return BlindProfile(payload, removed, masked_n, residual_pii_scan(payload, names, list(emap)))


def residual_pii_scan(payload: dict, names: list[str] = (), employers: list[str] = ()) -> str:
    """Re-run the PII detectors on the output. FAIL if anything is left."""
    blob = "\n".join(_walk(payload))
    for ph in PLACEHOLDER.values():
        blob = blob.replace(ph, " ")
    for s in _walk(payload):
        if any(find_pii(s).values()):
            return "FAIL"
    low = fold(blob).lower()
    for n in list(names) + list(employers):
        for v in {n, fold(n)}:
            if v and re.search(r"(?<![\w])" + r"\s+".join(re.escape(w) for w in fold(v).lower().split()) + r"(?![\w])", low):
                return "FAIL"
    return "PASS"
