"""E2 / E3: JD-aware extraction. The model returns verdicts with line ids per (CV, JD); code checks the ids,
copies the quotes and computes the 0-100 score with the same weights, caps and buckets as core's scorer."""
from __future__ import annotations

import json
import time
from pathlib import Path

from ats_core.pipeline import Criteria, rules
from ats_core.pipeline.extract import cost_usd, prompt_doc, render_data
from ats_core.pipeline.score import JUNIOR_CAP, WRONG_CAP, _round, _weights, band_of

from .common import DiskCache, ledger, sha

PROMPT = Path(__file__).with_name("prompts") / "jd_aware_v2.md"
PROMPT_VERSION = "jd_aware_v2"
# bench-local families: core has no mobile/qa/non_swe; recommended addition for core (see reports/silver-benchmark.md)
FAMS = [*rules.FAMILIES, "mobile", "qa", "non_swe"]


# silver treats these as adjacent (bad_fit/junior), not wrong_placement; fullstack ~ backend/frontend as in core
ADJACENT = [{"backend", "data"}, {"backend", "devops"}, {"data", "devops"}]


def fam_of(f):
    f = (f or "other").strip().lower()
    return f if f in FAMS else rules.norm_family(f)


def fam_match(a, b):
    a, b = fam_of(a), fam_of(b)
    if a == b or {a, b} in ADJACENT:
        return True
    return "fullstack" in (a, b) and (a in ("backend", "frontend") or b in ("backend", "frontend"))

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["cv_role_family", "relevant_years", "years_line_ids", "confidence", "items"],
    "properties": {
        "cv_role_family": {"type": "string", "enum": FAMS},
        "relevant_years": {"type": "number"},
        "years_line_ids": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number"},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["id", "verdict", "line_ids"],
            "properties": {"id": {"type": "string"}, "verdict": {"type": "string", "enum": ["met", "partial", "not_found"]},
                           "line_ids": {"type": "array", "items": {"type": "string"}}}}},
    },
}


def crit_items(c: Criteria) -> list[tuple[str, str, str]]:
    """(id, kind, text) in a stable order."""
    out = [(f"m{i}", "must_have", m.get("text", "")) for i, m in enumerate(c.must_haves, 1)]
    out += [(f"n{i}", "nice", m.get("text", "")) for i, m in enumerate(c.nice_to_haves, 1)]
    out += [(f"s{i}", "skill", s) for i, s in enumerate(c.skills, 1)]
    return out


def crit_hash(c: Criteria) -> str:
    return sha(json.dumps([c.title, c.role_family, c.required_years, crit_items(c)], sort_keys=True))[:16]


def render_user(masked, c: Criteria) -> str:
    rows = "\n".join(f"{i}\t[{k}]\t{t}" for i, k, t in crit_items(c))
    head = f"<job>\ntitle: {c.title}\nrole_family: {c.role_family}\nrequired_years: {c.required_years:g}\n</job>\n<criteria>\n{rows}\n</criteria>\n"
    return head + render_data(masked)


class JDAware:
    def __init__(self, model: str, cache_dir: Path, client, timeout: float = 90, cache: DiskCache | None = None, tool: str = "jdaware"):
        self.model, self.client, self.timeout, self.tool = model, client, timeout, tool
        self.cache = cache or DiskCache(cache_dir)
        self.system = PROMPT.read_text(encoding="utf-8")

    def call(self, masked, c: Criteria) -> dict:
        """Returns {data|None, cost, tin, tout, cold_ms, run_ms, hit, error}."""
        t0 = time.monotonic()
        sent = prompt_doc(masked)
        text = "\n".join(f"{ln.id}\t{ln.text}" for ln in sent.lines)
        key = sha(text, crit_hash(c), PROMPT_VERSION, self.model)
        got = self.cache.get(key)
        if got:
            return {**got, "hit": True, "cold_ms": got.get("cold_latency_ms", 0), "run_ms": int((time.monotonic() - t0) * 1000), "error": None}
        err = None
        for attempt in range(2):
            res = ledger.reserve(ledger.estimate_usd(self.model, len(self.system) + len(render_user(sent, c)), 3000), f"bench:{self.tool}",
                                 self.model, "jd-aware verdicts")  # raises CapExceeded: not caught below, the run stops
            try:
                resp = self.client.messages.create(
                    model=self.model, max_tokens=3000, system=self.system,
                    messages=[{"role": "user", "content": render_user(sent, c)}],
                    output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                    timeout=self.timeout)
                tin, tout = resp.usage.input_tokens, resp.usage.output_tokens
                res.commit(tin, tout, cost_usd(self.model, tin, tout))  # paid as soon as the reply exists
                body = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
                data = json.loads(body)
                ms = int((time.monotonic() - t0) * 1000)
                self.cache.tl.lat = ms
                payload = {"data": data, "tin": tin, "tout": tout, "cost": cost_usd(self.model, tin, tout)}
                self.cache.put(key, payload)
                return {**payload, "hit": False, "cold_ms": ms, "run_ms": ms, "error": None}
            except Exception as e:  # noqa: BLE001
                res.release()
                err = type(e).__name__
                if getattr(e, "status_code", 0) in range(400, 429) or getattr(e, "status_code", 0) in (431, 451):
                    break  # a 4xx other than 429 fails the same way again: no retry
                time.sleep(1.5)
        return {"data": None, "cost": 0.0, "tin": 0, "tout": 0, "cold_ms": 0, "run_ms": int((time.monotonic() - t0) * 1000), "hit": False, "error": err}


def score_from_verdicts(data: dict, c: Criteria, lines, weights: dict | None = None) -> dict:
    """Same weights, caps and bucket order as core's score(); verdicts come from the model, math from code."""
    byid = {ln.id: ln for ln in lines}
    ver = {}
    for it in data.get("items", []):
        ids = [i for i in it.get("line_ids", []) if i in byid]
        v = it.get("verdict")
        ver[it.get("id")] = (v if v in ("met", "partial") and ids else "not_found", [byid[i] for i in ids])

    def unit(v):
        return 1.0 if v == "met" else 0.5 if v == "partial" else 0.0

    def group(prefix, n):
        res = [ver.get(f"{prefix}{i}", ("not_found", [])) for i in range(1, n + 1)]
        return res, sum(unit(v) for v, _ in res), [ln for _, l in res for ln in l[:2]]

    mh, mh_u, mh_l = group("m", len(c.must_haves))
    nh, nh_u, nh_l = group("n", len(c.nice_to_haves))
    sk, sk_u, sk_l = group("s", len(c.skills))
    n_met = sum(1 for v, _ in mh if v == "met")
    yl = [byid[i] for i in data.get("years_line_ids", []) if i in byid]
    yrs = max(0.0, float(data.get("relevant_years") or 0)) if yl else 0.0
    req = c.required_years
    w = _weights(weights)
    spec = [("must_haves", len(c.must_haves), mh_u / max(1, len(c.must_haves)), mh_l),
            ("years", 1 if (req > 0 or yrs) else 0, min(1.0, yrs / req) if req > 0 else (1.0 if yrs else 0.0), yl),
            ("skills", len(c.skills), sk_u / max(1, len(c.skills)), sk_l),
            ("nice", len(c.nice_to_haves), nh_u / max(1, len(c.nice_to_haves)), nh_l)]
    active = {k: w[k] for k, n, *_ in spec if n}
    scale = 100 / (sum(active.values()) or 1)
    total = sum(frac * w[k] * scale for k, n, frac, l in spec if n and l)
    raw = _round(total)
    fam = fam_of(data.get("cv_role_family"))
    if fam != "other" and not fam_match(fam, c.role_family):
        final, bucket = min(raw, WRONG_CAP), "wrong_placement"
    elif req > 0 and yrs < req / 2:
        final, bucket = min(raw, JUNIOR_CAP), "junior"
    else:
        final = raw
        bucket = "bad_fit" if final < 55 else "good" if final < 80 or n_met < len(c.must_haves) else "best_fit"
    reason = f"{final} · {band_of(final)} · {n_met}/{len(c.must_haves)} must-haves · {yrs:g} years ({req:g} asked) · {sum(v != 'not_found' for v, _ in sk)}/{len(c.skills)} skills"
    return {"score": final, "band": band_of(final), "bucket": bucket, "reason": reason}
