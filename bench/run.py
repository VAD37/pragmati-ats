"""Benchmark scoring engines against the silver labels. Every engine feeds the same deterministic 0-100 rule.

  E0 rules-only (no AI)            E1 haiku JD-independent facts + keyword match (current pipeline)
  E2 haiku JD-aware verdicts       E3 sonnet JD-aware verdicts (dev60 subset only)

uv run python bench/run.py --engine e1 --split test --report
Builders tune bench/criteria on --split dev only; a reviewer runs --split test.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT))
from ats_core.pipeline import (AnthropicAI, Criteria, PipelineCtx, cache_key, extract, mask,  # noqa: E402
                               parse_file, score)
from ats_core.pipeline.extract import DEFAULT_MODEL, DictCache  # noqa: E402
from ats_core.pipeline.mask import find_pii  # noqa: E402
from ats_core.pipeline.score import band_of  # noqa: E402
from bench.engines.common import LOCAL, DiskCache, KeyedCache, LedgerMixin, api_key, ledger, log_spend, mask_version  # noqa: E402
from bench.engines.jdaware import JDAware, fam_match, score_from_verdicts  # noqa: E402
from ats_core.pipeline import rules as _rules  # noqa: E402

_rules.families_match = fam_match  # bench rule variant: adjacent families (backend/data/devops) are not wrong_placement, for every engine

RES = LOCAL / "results"
REPORT = ROOT / "reports/silver-benchmark.md"
BAND = {"best_fit": "A", "good": "B", "bad_fit": "C", "junior": "C", "wrong_placement": "D"}
BANDS, BUCKETS = "ABCD", ["best_fit", "good", "junior", "bad_fit", "wrong_placement", "manual_review"]
ENGINES = {"core": "CORE haiku-5-5 (core/ats_core/pipeline assess + score)", "e0": "E0 rules-only", "e1": "E1 haiku-5-5 facts + keywords", "e2": "E2 haiku-5-5 JD-aware", "e3": "E3 sonnet-5-5 JD-aware"}
FLOOR = 30  # scoring.md anchors: bad_fit 30-54, junior 30-69; only wrong_placement may fall below 30
MODEL = {"core": "claude-haiku-5-5", "e0": None, "e1": "claude-haiku-5-5", "e2": "claude-haiku-5-5", "e3": "claude-sonnet-5-5"}


def jl(p):
    return [json.loads(x) for x in open(p, encoding="utf-8")]


class TimedAI(LedgerMixin, AnthropicAI):
    tool = "bench:e1"

    def __init__(self, cache: DiskCache, **kw):
        super().__init__(**kw)
        self.cache = cache

    def extract(self, masked, prompt_version):
        t = time.monotonic()
        try:
            raw = super().extract(masked, prompt_version)
        finally:
            self.cache.tl.lat = int((time.monotonic() - t) * 1000)
        # core's finalize_roles crashes on year-only dates ("2019"); normalise here until the pipeline does it
        import re
        for f in raw.get("facts", []) if isinstance(raw, dict) else []:
            v = f.get("value", {}) if isinstance(f, dict) else {}
            for k, fill in (("start", "01"), ("end", "12")):
                x = v.get(k)
                if x and x != "present":
                    m = re.match(r"^(\d{4})(?:-(\d{1,2}))?", str(x))
                    v[k] = f"{m.group(1)}-{int(m.group(2) or fill):02d}" if m else ""
                    if not v[k]:
                        v.pop(k)
        return raw


class CoreAI(LedgerMixin, AnthropicAI):
    tool = "bench:core"

    """The product adapter with the call latency stored beside the cached reply (so reruns can still report cold latency)."""

    def __init__(self, cache: DiskCache, **kw):
        super().__init__(**kw)
        self.cache = cache

    def assess(self, masked, crit, prompt_version):
        t = time.monotonic()
        try:
            return super().assess(masked, crit, prompt_version)
        finally:
            self.cache.tl.lat = int((time.monotonic() - t) * 1000)


def legacy(ex):
    """E0/E1 baselines: a JD-independent Extraction scored by core's keyword rules (items=None path) on the stored lines."""
    from ats_core.pipeline import Assessment
    return Assessment(**{f: getattr(ex, f) for f in ex.__dataclass_fields__})


def spearman(x, y):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r, i = [0.0] * len(v), 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r

    if len(x) < 3:
        return None
    a, b = ranks(x), ranks(y)
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    num = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    den = math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))
    return round(num / den, 3) if den else None


def load_crit() -> dict[str, Criteria]:
    return {p.stem: Criteria(**json.loads(p.read_text(encoding="utf-8"))) for p in sorted((ROOT / "bench/criteria").glob("jd-*.json"))}


def pick_ids(split_name: str) -> set[str]:
    sp = json.loads((ROOT / "bench/split.json").read_text())
    if split_name == "all":
        return set(sp["dev"] + sp["test"])
    if split_name == "dev60":  # fixed 60-CV dev subset for the sonnet engine
        return set(sorted(sp["dev"], key=lambda i: hashlib.sha1(("d60" + i).encode()).hexdigest())[:60])
    return set(sp[split_name])


def ctx_for(engine, cv, c):
    """(crit hash, prompt version, model) that, with the cv id and raw-text sha, key the bench cache."""
    from ats_core.pipeline import PROMPT_VERSION, criteria_hash
    from bench.engines import jdaware
    if engine == "e1":
        return "-", "extract_v1", DEFAULT_MODEL
    if engine == "core":
        return criteria_hash(c), PROMPT_VERSION, DEFAULT_MODEL
    return jdaware.crit_hash(c), jdaware.PROMPT_VERSION, MODEL[engine]


def legacy_key(engine, m, c):
    """The old masked-text key, used only to promote entries written before the new keying."""
    from ats_core.pipeline import assess_key
    from ats_core.pipeline.extract import prompt_doc
    from bench.engines import jdaware
    if engine == "e1":
        return cache_key(m, "extract_v1", DEFAULT_MODEL)
    if engine == "core":
        return assess_key(m, c, DEFAULT_MODEL)
    text = "\n".join(f"{ln.id}\t{ln.text}" for ln in prompt_doc(m).lines)
    return jdaware.sha(text, jdaware.crit_hash(c), jdaware.PROMPT_VERSION, MODEL[engine])


def engine_cache(st, engine):
    return st["cache"] if engine in ("core", "e1") else st["jd"].cache


def masked_of(cv):
    m = mask(parse_file("cv.txt", cv["text"].encode()))
    if any(find_pii("\n".join(ln.text for ln in m.lines)).values()):
        raise SystemExit(f"residual PII in {cv['id']}: abort, nothing sent")
    return m


def sd(s):
    return {"score": s.score, "band": s.band, "bucket": s.bucket, "reason": s.reason}


def run_cv(engine, cv, crits, st):
    """-> rows {jd: {score, band, bucket, reason}}, calls [{cost, cold_ms, run_ms, hit, fallback, ai}]"""
    m = masked_of(cv)
    if engine != "e0":
        cache = engine_cache(st, engine)
        cache.set_ctx(cv["id"], cv["text"], *ctx_for(engine, cv, next(iter(crits.values()))))
    if engine in ("e0", "e1"):
        ex = extract(m, st["ctx"])
        cold_cost, cold_ms = ex.cost_usd, ex.latency_ms
        if ex.cache_hit:
            p = st["cache"].get(cache_key(m, "extract_v1", DEFAULT_MODEL))
            cold_cost, cold_ms = p["cost_usd"], p.get("cold_latency_ms", 0)
        rows = {jd: sd(score(legacy(ex), c, m.lines)) for jd, c in crits.items()}
        return rows, [{"cost": cold_cost, "cold_ms": cold_ms, "run_ms": ex.latency_ms, "hit": ex.cache_hit,
                       "fallback": ex.fallback_reason, "ai": ex.screened_by == "ai", "fresh": not ex.cache_hit and ex.screened_by == "ai"}]
    if engine == "core":  # the product path: assess() then score(); one AI call per (CV, job)
        from ats_core.pipeline import assess, assess_key
        rows, calls = {}, []
        for jd, c in crits.items():
            st["cache"].set_ctx(cv["id"], cv["text"], *ctx_for(engine, cv, c))
            a = assess(m, c, st["ctx"])
            rows[jd] = sd(score(a, c, m.lines))
            cold_cost, cold_ms = a.cost_usd, a.latency_ms
            if a.cache_hit:
                p = st["cache"].get(assess_key(m, c, DEFAULT_MODEL))
                cold_cost, cold_ms = p["cost_usd"], p.get("cold_latency_ms", 0)
            calls.append({"cost": cold_cost, "cold_ms": cold_ms, "run_ms": a.latency_ms, "hit": a.cache_hit, "fallback": a.fallback_reason,
                          "ai": a.screened_by == "ai", "fresh": not a.cache_hit and a.screened_by == "ai"})
        return rows, calls
    rows, calls = {}, []
    for jd, c in crits.items():
        st["jd"].cache.set_ctx(cv["id"], cv["text"], *ctx_for(engine, cv, c))
        r = st["jd"].call(m, c)
        if r["data"] is None:  # fall back to the rules-only score for this pair
            ex = extract(m, st["ctx0"])
            rows[jd] = sd(score(legacy(ex), c, m.lines))
        else:
            rows[jd] = score_from_verdicts(r["data"], c, m.lines)
        calls.append({"cost": r["cost"], "cold_ms": r["cold_ms"], "run_ms": r["run_ms"], "hit": r["hit"], "fallback": r["error"],
                      "ai": r["data"] is not None, "fresh": not r["hit"] and r["data"] is not None})
    return rows, calls


def preflight(args, engine, cvs, crits, st):
    """Count hits / stale (mask changed) / misses before any request; --dry-run stops here; over $1 needs --confirm-spend."""
    cache = engine_cache(st, engine)
    n = {"hit": 0, "stale": 0, "miss": 0}
    for cv in cvs:
        m = masked_of(cv)
        for c in ([next(iter(crits.values()))] if engine == "e1" else crits.values()):
            new = cache.set_ctx(cv["id"], cv["text"], *ctx_for(engine, cv, c))
            n[cache.status(new, legacy_key(engine, m, c))] += 1
    calls = n["miss"] + (n["stale"] if args.refresh_masked else 0)
    per = cache.avg_cost(0.004 if "haiku" in MODEL[engine] else 0.02)
    est = round(calls * per, 4)
    print(f"preflight {engine} {args.split}: {len(cvs)} CVs, cached {n['hit']}, stale-mask {n['stale']}, new {n['miss']}; "
          f"{calls} calls ~${est:.2f}; mask version {mask_version()}; ledger ${ledger.total_usd():.2f} of ${ledger.cap_usd():.2f} cap")
    if n["stale"] and not args.refresh_masked:
        print(f"  {n['stale']} cached replies were produced under another mask version: reused as is, nothing re-paid. "
              f"--refresh-masked would re-call them (~${n['stale'] * per:.2f}).")
    if args.dry_run:
        raise SystemExit(0)
    try:
        ledger.require_confirm(est, args.confirm_spend)
    except ledger.NeedsConfirm as e:
        raise SystemExit(str(e)) from e


def run(args):
    engine = args.engine
    ids = pick_ids(args.split)
    pool = {r["id"]: r for r in jl(LOCAL / "pool.jsonl")}
    labels = {r["cv_id"]: r for r in jl(LOCAL / "labels.jsonl") if r["cv_id"] in ids}
    crits = load_crit()
    st: dict = {"ctx0": PipelineCtx(ai=None, ai_enabled=False, fault=None, cache=DictCache())}
    workers = 1
    if engine == "e0":
        st["ctx"] = st["ctx0"]
    else:
        key = api_key()
        if not key:
            raise SystemExit("no ANTHROPIC_API_KEY")
        os.environ["ANTHROPIC_API_KEY"] = key
        workers = 8
        import anthropic
        if engine == "core":
            cache = KeyedCache(LOCAL / "extract_cache_core", args.refresh_masked)
            st["cache"] = cache
            st["ctx"] = PipelineCtx(ai=CoreAI(cache, model=DEFAULT_MODEL, timeout=90), ai_enabled=True, fault=None, cache=cache, model=DEFAULT_MODEL)
        elif engine == "e1":
            cache = KeyedCache(LOCAL / "extract_cache", args.refresh_masked)
            st["cache"] = cache
            st["ctx"] = PipelineCtx(ai=TimedAI(cache, model=DEFAULT_MODEL, timeout=90), ai_enabled=True, fault=None, cache=cache, model=DEFAULT_MODEL)
        else:
            st["jd"] = JDAware(MODEL[engine], LOCAL / f"extract_cache_{engine}", anthropic.Anthropic(max_retries=0), cache=KeyedCache(LOCAL / f"extract_cache_{engine}", args.refresh_masked), tool=engine)
    cvs = [pool[i] for i in sorted(labels)]
    if engine != "e0":
        preflight(args, engine, cvs, crits, st)
    t0 = time.monotonic()
    with ThreadPoolExecutor(workers) as ex_:
        results = list(ex_.map(lambda c: run_cv(engine, c, crits, st), cvs))
    pairs, per_cv = [], []
    for cv, (rows, calls) in zip(cvs, results):
        lb = labels[cv["id"]]
        vi = lb["profile"].get("lang") == "vi" or cv["source"] == "vn"
        per_cv.append({"id": cv["id"], "vi": vi, "calls": calls})
        for s in lb["scores"]:
            r = rows[s["jd_id"]]
            raw = r["score"]
            fl = max(raw, FLOOR) if r["bucket"] not in ("wrong_placement", "manual_review") else raw
            pairs.append({"cv": cv["id"], "jd": s["jd_id"], "vi": vi, "silver": s["score"], "sbucket": s["bucket"], **r,
                          "score": fl, "band": band_of(fl), "raw_score": raw, "raw_band": r["band"],
                          "sreason": s.get("reasoning", "")})
    fresh = sum(c["cost"] for p in per_cv for c in p["calls"] if c["fresh"])
    if fresh and MODEL[engine]:
        log_spend(engine, MODEL[engine], fresh, sum(1 for p in per_cv for c in p["calls"] if c["fresh"]))
    from ats_core.pipeline import RULE_VERSION
    agg = {"engine": engine, "split": args.split, "n_cv": len(cvs), "n_pairs": len(pairs), "rule_version": RULE_VERSION,
           "all": metrics(pairs), "vi": metrics([p for p in pairs if p["vi"]]),
           "nofloor": metrics([{**p, "score": p["raw_score"], "band": p["raw_band"]} for p in pairs]), "cost": cost_stats(per_cv),
           "wall_s": round(time.monotonic() - t0, 1), "cv_ids": sorted(labels), "vi_n": sum(p["vi"] for p in per_cv)}
    RES.mkdir(exist_ok=True)
    (RES / f"{engine}_{args.split}.json").write_text(json.dumps(agg, indent=1))
    (RES / f"pairs_{engine}_{args.split}.json").write_text(json.dumps(pairs))
    write_worst(pairs, engine, args.split)
    print(engine, args.split, f"cv={agg['n_cv']}", summary(agg["all"]), "| VI", summary(agg["vi"]), "|", agg["cost"])
    if args.report:
        write_report()


def metrics(pairs):
    if not pairs:
        return {"n": 0}
    per = {}
    for jd in sorted({p["jd"] for p in pairs}):
        sub = [p for p in pairs if p["jd"] == jd]
        per[jd] = spearman([p["silver"] for p in sub], [p["score"] for p in sub])
    wp = [p for p in pairs if p["sbucket"] == "wrong_placement"]
    bm, km = defaultdict(Counter), defaultdict(Counter)
    for p in pairs:
        bm[BAND[p["sbucket"]]][p["band"]] += 1
        km[p["sbucket"]][p["bucket"]] += 1
    return {"n": len(pairs), "spearman": spearman([p["silver"] for p in pairs], [p["score"] for p in pairs]), "spearman_per_jd": per,
            "band_agreement": round(sum(BAND[p["sbucket"]] == p["band"] for p in pairs) / len(pairs), 3),
            "wp_n": len(wp), "wp_recall": round(sum(p["bucket"] == "wrong_placement" for p in wp) / len(wp), 3) if wp else None,
            "wp_recall_band_d": round(sum(p["band"] == "D" for p in wp) / len(wp), 3) if wp else None,
            "band_matrix": {a: {b: bm[a][b] for b in BANDS} for a in BANDS},
            "bucket_matrix": {a: {b: km[a][b] for b in BUCKETS} for a in BUCKETS[:5]}}


def cost_stats(per_cv):
    allc = [c for p in per_cv for c in p["calls"]]
    ai = [c for c in allc if c["ai"]]
    n_cv, n_pair = len(per_cv), len(per_cv) * 10
    tot = sum(c["cost"] for c in ai)
    cv_cold_ms = [sum(c["cold_ms"] for c in p["calls"]) for p in per_cv]
    cv_run_ms = [sum(c["run_ms"] for c in p["calls"]) for p in per_cv]
    return {"cold_usd_per_cv": round(tot / n_cv, 5) if n_cv else 0, "cold_usd_per_cv_jd": round(tot / n_pair, 6) if n_pair else 0,
            "cold_usd_total": round(tot, 4), "cached_usd": 0.0,
            "cold_ms_per_cv_median": int(statistics.median(cv_cold_ms)) if cv_cold_ms else 0,
            "cold_ms_per_call_median": int(statistics.median([c["cold_ms"] for c in ai])) if ai else 0,
            "cached_ms_per_cv_median": int(statistics.median(cv_run_ms)) if cv_run_ms else 0,
            "ai_calls": len(ai), "calls": len(allc), "fallbacks": dict(Counter(c["fallback"] for c in allc if c["fallback"])),
            "fresh_calls_this_run": sum(1 for c in allc if c["fresh"]),
            "fresh_usd_this_run": round(sum(c["cost"] for c in allc if c["fresh"]), 4)}


def summary(m):
    if not m.get("n"):
        return "n=0"
    mn = min((v for v in m["spearman_per_jd"].values() if v is not None), default=None)
    return f"rho={m['spearman']} minJD={mn} band={m['band_agreement']} wp_recall={m['wp_recall']}(n={m['wp_n']})"


def write_worst(pairs, engine, split):
    top = sorted(pairs, key=lambda p: -abs(p["score"] - p["silver"]))[:20]
    L = [f"# Worst disagreements ({engine}, {split}) LOCAL ONLY, CV-derived text\n"]
    for p in top:
        L.append(f"## {p['cv']} x {p['jd']}: silver {p['silver']} {p['sbucket']} vs product {p['score']} {p['bucket']}\n"
                 f"- silver: {p['sreason']}\n- product: {p['reason']}\n")
    (LOCAL / f"worst_{engine}_{split}.md").write_text("\n".join(L))
    if split == "test" and engine == "e1" or split == "test" and not (LOCAL / "worst.md").exists():
        (LOCAL / "worst.md").write_text("\n".join(L))


def tick(v, t):
    return "n/a" if v is None else ("PASS" if v >= t else "FAIL")


def mx(title, m, rows, cols):
    out = [title, "", "| silver \\ product | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    out += [f"| {r} | " + " | ".join(str(m[r][c]) for c in cols) + " |" for r in rows]
    return out + [""]


def minjd(m):
    v = [x for x in m["spearman_per_jd"].values() if x is not None]
    return min(v) if v else None


def table(split, engines):
    f = {e: RES / f"{e}_{split}.json" for e in engines}
    got = {e: json.loads(p.read_text()) for e, p in f.items() if p.exists()}
    if not got:
        return [f"Not run yet: {split}.", ""]
    hdr = ["Metric (target)"] + [f"{ENGINES[e]} all" for e in got] + [f"{ENGINES[e]} VI" for e in got]
    L = ["| " + " | ".join(hdr) + " |", "|---|" + "---|" * (len(hdr) - 1)]

    def row(name, t, fn):
        cells = []
        for key in ("all", "vi"):
            for e, a in got.items():
                m = a[key]
                v = fn(m) if m.get("n") else None
                cells.append("n/a" if v is None else f"{v} {tick(v, t)}")
        return f"| {name} (>= {t:g}) | " + " | ".join(cells) + " |"

    L += [row("Spearman pooled", 0.7, lambda m: m["spearman"]), row("Spearman worst JD", 0.7, minjd),
          row("Band agreement", 0.8, lambda m: m["band_agreement"]), row("wrong_placement recall", 0.95, lambda m: m["wp_recall"])]
    L += ["| Spearman pooled, core rule without the 30 floor | " + " | ".join(str(a["nofloor"]["spearman"]) for a in got.values()) + " | | |",
          "| Band agreement, core rule without the 30 floor | " + " | ".join(str(a["nofloor"]["band_agreement"]) for a in got.values()) + " | | |"]
    L += ["| CVs / pairs | " + " | ".join(f"{a['n_cv']} / {a['n_pairs']}" for a in got.values()) + " | "
          + " | ".join(f"{a['vi_n']} CVs" for a in got.values()) + " |"]
    L += ["| wrong_placement pairs (all / VI) | " + " | ".join(str(a["all"]["wp_n"]) for a in got.values()) + " | "
          + " | ".join(str(a["vi"].get("wp_n", 0)) for a in got.values()) + " |", ""]
    L += ["Cost and latency (extraction cold; cached reruns cost $0):", "",
          "| Engine | $ per CV cold | $ per (CV, JD) cold | ms per CV cold (median) | ms per call cold (median) | ms per CV cached | AI calls / calls | fallbacks |",
          "|---|---|---|---|---|---|---|---|"]
    for e, a in got.items():
        c = a["cost"]
        L.append(f"| {ENGINES[e]} | {c['cold_usd_per_cv']} | {c['cold_usd_per_cv_jd']} | {c['cold_ms_per_cv_median']} | {c['cold_ms_per_call_median']} | "
                 f"{c['cached_ms_per_cv_median']} | {c['ai_calls']} / {c['calls']} | {c['fallbacks'] or 'none'} |")
    L.append("")
    for e, a in got.items():
        L += [f"Spearman per JD, {ENGINES[e]}: " + ", ".join(f"{k[3:]}={v}" for k, v in a["all"]["spearman_per_jd"].items()), ""]
    for e, a in got.items():
        L += mx(f"Band confusion, {ENGINES[e]}, all (rows silver mapped band, columns product band)", a["all"]["band_matrix"], list(BANDS), list(BANDS))
        if a["vi"].get("n"):
            L += mx(f"Band confusion, {ENGINES[e]}, Vietnamese", a["vi"]["band_matrix"], list(BANDS), list(BANDS))
        L += mx(f"Bucket confusion, {ENGINES[e]}, all (rows silver bucket, columns product bucket)", a["all"]["bucket_matrix"], BUCKETS[:5], BUCKETS)
    first = next(iter(got.values()))
    L += ["CV ids: " + ", ".join(first["cv_ids"]), ""]
    return L


def write_report():
    spend = sum(json.loads(x)["usd"] for x in open(LOCAL / "spend.jsonl")) if (LOCAL / "spend.jsonl").exists() else 0
    L = ["# Silver benchmark", "",
         "Scoring engines against the silver labels (claude-fable-5-2) on held-out CVs. All engines feed the same deterministic 0-100 rule "
         "(weights 50/20/20/10, caps, bucket order, plus the scoring.md anchor floor: in-family scores are at least 30, only wrong_placement may score lower); no model outputs a score. Only aggregates and CV ids are here; CV text, reasons and "
         "worst cases stay in `.agents/local/silver/`.", "",
         "Engines: E0 rules-only. E1 haiku-5-5 JD-independent facts then keyword match (current pipeline). E2 haiku-5-5 per (CV, JD) verdicts "
         "with line ids, code computes the score. E3 as E2 with sonnet-5-5, on a 60-CV dev subset only.", "",
         "Rerun: `uv run python bench/run.py --engine e0|e1|e2 --split test --report`; E3: `--engine e3 --split dev60`. "
         "Tune on dev only; see `bench/README.md`.", "", f"AI spend logged so far: ${spend:.2f} of $15.", "",
         "## Test split", ""] + table("test", ["e0", "e1", "e2"])
    L += ["## Dev subset (60 CVs), all four engines", ""] + table("dev60", ["e0", "e1", "e2", "e3"])
    L += ["## Limits of silver", "",
          "- One model's labels (claude-fable-5-2), spot-checked by another model, not human ground truth. Labels that look wrong are listed by id in `bench/TUNING.md` and not fitted.",
          "- The Vietnamese slice is small and has few best_fit pairs. best_fit is rare in silver, so band A is barely tested.",
          "- Silver judges meaning from the full JD text; E0 and E1 match hand-written keywords, so part of their gap is criteria quality.",
          "- E2/E3 criteria texts were tuned on dev only; test was run once per engine.", ""]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(L))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=list(ENGINES), default="e0")
    ap.add_argument("--ai", choices=["mock", "anthropic"], help="legacy alias: mock=e0, anthropic=e1")
    ap.add_argument("--split", choices=["dev", "test", "all", "dev60"], default="dev")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="count cached/new calls and estimate the cost; send nothing")
    ap.add_argument("--confirm-spend", action="store_true", help="required when the estimate is over $1")
    ap.add_argument("--refresh-masked", action="store_true", help="re-call (and pay for) replies cached under an older mask version")
    a = ap.parse_args()
    if a.ai:
        a.engine = "e0" if a.ai == "mock" else "e1"
    try:
        run(a)
    except ledger.CapExceeded as e:
        raise SystemExit(f"STOPPED: {e}") from e
