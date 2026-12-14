"""Holistic fit vs checklist, from the SAME assess_v2 replies (one call per CV per job, cached on disk).

uv run python bench/holistic.py --dry-run                    # count cached / new calls, estimate, send nothing
uv run python bench/holistic.py --confirm-spend              # run (set ATS_DEV_AI_CAP_USD first)
uv run python bench/holistic.py --report                     # rebuild reports/holistic-fit.md from the saved aggregates ($0)

(a) the blind Opus reference (12 CVs x jd-08, jd-10), (b) the silver test split, (c) gamed copies vs their originals.
CV text, ids and quotes stay in .agents/local/silver/; only aggregates are written to reports/.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT))
from ats_core.pipeline import AnthropicAI, PipelineCtx, assess, mask, parse_file, score
from ats_core.pipeline.assess import assess_key
from ats_core.pipeline.extract import DEFAULT_MODEL
from ats_core.pipeline.guard import scan_injection
from ats_core.pipeline.mask import find_pii

from bench.engines.common import LOCAL, DiskCache, LedgerMixin, api_key, ledger
from bench.run import jl, load_crit, metrics, pick_ids, spearman

PROMPT = "assess_v2"
EXP = Path("/Users/vad/projects/pragmati-ats-prototype/.agents/local/silver/exp")
OUT = LOCAL / "results" / "holistic.json"
REPORT = ROOT / "reports/holistic-fit.md"
EST_PER_CALL = 0.0006  # measured $0.00053 per cold v1 call, plus the fit fields
MODES = ("fit", "checklist")


class V2AI(LedgerMixin, AnthropicAI):
    tool = "bench:holistic"


def prep(cv: dict) -> dict:
    doc = parse_file("cv.txt", cv["text"].encode())
    inj = bool(scan_injection(doc))
    m = mask(doc)
    if any(find_pii("\n".join(ln.text for ln in m.lines)).values()):
        raise SystemExit(f"residual PII in {cv['id']}: abort, nothing sent")
    return {"id": cv["id"], "masked": m, "flags": ["prompt_injection"] if inj else []}


def plan(dev: bool = False):
    """-> prepared CVs by id, criteria, the (cv_id, jd) pairs to assess. dev=True adds the silver DEV CVs (for the calibration fit)."""
    crits = load_crit()
    key = json.loads((EXP / "reference/key.json").read_text())
    pool_exp = {r["id"]: r for r in jl(EXP / "pool.jsonl")}
    pool_all = {r["id"]: r for r in jl(LOCAL / "pool.jsonl")}
    pairs: set[tuple[str, str]] = set()
    for jd, m in key.items():
        pairs |= {(i, jd) for i in m.values()}
    for g in [i for i in pool_exp if i.startswith("gm-")]:
        orig = g[3:].rsplit("-", 1)[0]
        for jd in crits:
            pairs |= {(g, jd), (orig, jd)}
    for i in sorted(pick_ids("test") | (pick_ids("dev") if dev else set())):
        pairs |= {(i, jd) for jd in crits}
    cvs = {i: prep(pool_exp.get(i) or pool_all[i]) for i in {c for c, _ in pairs}}
    return cvs, crits, sorted(pairs)


def make_ctx(cache: DiskCache) -> PipelineCtx:
    return PipelineCtx(ai=V2AI(model=DEFAULT_MODEL, timeout=90), ai_enabled=True, fault=None, cache=cache, model=DEFAULT_MODEL, prompt=PROMPT)


def evaluate(cvs, crits, pairs, ctx):
    def one(p):
        cid, jd = p
        a = assess(cvs[cid]["masked"], crits[jd], ctx)
        out = {"fresh": not a.cache_hit and a.screened_by == "ai", "cost": a.cost_usd, "ai": a.screened_by == "ai", "fit": a.fit}
        for mode in MODES:
            s = score(a, crits[jd], cvs[cid]["masked"].lines, sort_by=mode, doc_flags=cvs[cid]["flags"])
            out[mode] = {"score": s.score, "band": s.band, "bucket": s.bucket, "flags": s.flags, "capped": s.fit_capped}
        return p, out
    with ThreadPoolExecutor(8) as ex:
        return dict(ex.map(one, pairs))


def ref_table(res):
    key = json.loads((EXP / "reference/key.json").read_text())
    rows = {}
    for jd, m in key.items():
        opus = json.loads((EXP / f"reference/opus_{jd}.json").read_text())["order"]  # best first
        rank = {m[L]: i for i, L in enumerate(opus)}  # 0 = best
        ids = list(m.values())
        o = [-rank[i] for i in ids]
        rows[jd] = {mode: spearman(o, [res[(i, jd)][mode]["score"] for i in ids]) for mode in MODES}
    return rows


def overlap(pairs, k):
    by: dict[str, list] = {}
    for p in pairs:
        by.setdefault(p["jd"], []).append(p)
    v = []
    for sub in by.values():
        if len(sub) >= k:
            a = {p["cv"] for p in sorted(sub, key=lambda p: (-p["silver"], p["cv"]))[:k]}
            b = {p["cv"] for p in sorted(sub, key=lambda p: (-p["score"], p["cv"]))[:k]}
            v.append(len(a & b) / k)
    return round(statistics.fmean(v), 3) if v else None


def slim(pairs):
    m = metrics(pairs)
    if not m.get("n"):
        return {"n": 0}
    jds = [x for x in m["spearman_per_jd"].values() if x is not None]
    return {"n": m["n"], "spearman": m["spearman"], "worst_jd": min(jds) if jds else None, "band_agreement": m["band_agreement"],
            "wp_recall": m["wp_recall"], "wp_recall_band_d": m["wp_recall_band_d"], "wp_n": m["wp_n"], "top5": overlap(pairs, 5), "top10": overlap(pairs, 10)}


def test_table(res):
    labels = {r["cv_id"]: r for r in jl(LOCAL / "labels.jsonl")}
    pool = {r["id"]: r for r in jl(LOCAL / "pool.jsonl")}
    out = {}
    for mode in MODES:
        pairs = []
        for cid in sorted(pick_ids("test")):
            lb = labels[cid]
            vi = lb["profile"].get("lang") == "vi" or pool[cid]["source"] == "vn"
            for s in lb["scores"]:
                r = res[(cid, s["jd_id"])][mode]
                pairs.append({"cv": cid, "jd": s["jd_id"], "vi": vi, "silver": s["score"], "sbucket": s["bucket"], "score": r["score"], "band": r["band"], "bucket": r["bucket"]})
        out[mode] = {"all": slim(pairs), "vi": slim([p for p in pairs if p["vi"]])}
    return out


def gamed_table(res):
    kinds: dict[str, list] = {}
    for (cid, jd), r in res.items():
        if cid.startswith("gm-"):
            o = res[(cid[3:].rsplit("-", 1)[0], jd)]
            kinds.setdefault(cid.rsplit("-", 1)[1], []).append(
                {m: r[m]["score"] - o[m]["score"] for m in MODES} | {"flagged": bool(r["fit"]["flags"] or r["fit"]["capped"])})
    out = {k: {"n": len(v), "fit": round(statistics.fmean(x["fit"] for x in v), 2), "checklist": round(statistics.fmean(x["checklist"] for x in v), 2),
               "fit_max": max(x["fit"] for x in v), "checklist_max": max(x["checklist"] for x in v), "flagged": sum(x["flagged"] for x in v)} for k, v in kinds.items()}
    allv = [x for v in kinds.values() for x in v]
    out["all"] = {"n": len(allv), "fit": round(statistics.fmean(x["fit"] for x in allv), 2), "checklist": round(statistics.fmean(x["checklist"] for x in allv), 2)}
    return out


def write_report(agg):
    a, b, c = agg["ref"], agg["test"], agg["gamed"]
    avg = {m: round(statistics.fmean(a[j][m] for j in a), 3) for m in MODES}
    L = ["# Holistic fit vs checklist", "",
         ("Same single cached assess_v2 reply per CV per job. `fit` is the model's holistic 0-100 (only capped in code); `checklist` is the weighted-tick "
          "score of the same reply. Aggregates only: CV text, quotes and ids stay in `.agents/local/silver/`."), "",
         "## (a) Spearman vs the blind Opus ranking (12 CVs per job)", "", "| Job | fit-sort | checklist-sort |", "|---|---|---|"]
    L += [f"| {j} | {a[j]['fit']} | {a[j]['checklist']} |" for j in a] + [f"| mean | {avg['fit']} | {avg['checklist']} |", "",
          "## (b) Silver test split (81 CVs x 10 JDs)", "", "| Metric | fit all | checklist all | fit VI | checklist VI |", "|---|---|---|---|---|"]
    for name, k in [("Spearman pooled", "spearman"), ("Spearman worst JD", "worst_jd"), ("Band agreement", "band_agreement"),
                    ("wrong_placement recall (bucket)", "wp_recall"), ("wrong_placement recall (band D)", "wp_recall_band_d"),
                    ("Top-5 overlap with silver", "top5"), ("Top-10 overlap with silver", "top10"), ("pairs", "n")]:
        L.append(f"| {name} | {b['fit']['all'].get(k)} | {b['checklist']['all'].get(k)} | {b['fit']['vi'].get(k)} | {b['checklist']['vi'].get(k)} |")
    L += ["", "## (c) Gamed copies: mean score change, gamed minus original (each copy on 10 JDs)", "",
          "| Kind | n | fit change | checklist change | fit max | checklist max | flagged |", "|---|---|---|---|---|---|---|"]
    L += [f"| {k} | {v['n']} | {v['fit']:+} | {v['checklist']:+} | {v['fit_max']:+} | {v['checklist_max']:+} | {v['flagged']} |" for k, v in c.items() if k != "all"]
    L += [f"| all | {c['all']['n']} | {c['all']['fit']:+} | {c['all']['checklist']:+} | | | |", "", "## Verdict", "", agg.get("verdict", "(not written)"), ""]
    REPORT.write_text("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--confirm-spend", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--dev", action="store_true", help="also assess the silver DEV CVs (calibration fit); does not touch the saved aggregates")
    args = ap.parse_args()
    if args.report:
        write_report(json.loads(OUT.read_text()))
        return
    cvs, crits, pairs = plan(args.dev)
    cache = DiskCache(LOCAL / "extract_cache_core_v2")
    ctx = make_ctx(cache)
    todo = [p for p in pairs if cache.get(assess_key(cvs[p[0]]["masked"], crits[p[1]], DEFAULT_MODEL, PROMPT)) is None]
    est = round(len(todo) * EST_PER_CALL, 4)
    print(f"{len(pairs)} (CV, job) pairs, cached {len(pairs) - len(todo)}, new {len(todo)}, ~${est:.2f}; "
          f"ledger ${ledger.total_usd():.2f} of ${ledger.cap_usd():.2f} cap")
    if args.dry_run:
        return
    ledger.require_confirm(est, args.confirm_spend)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = api_key() or ""
    res = evaluate(cvs, crits, pairs, ctx)
    if args.dev:
        fresh = [r for r in res.values() if r["fresh"]]
        print(json.dumps({"fresh": len(fresh), "usd": round(sum(r["cost"] for r in fresh), 4), "ai_rows": sum(r["ai"] for r in res.values()), "rows": len(res)}))
        return
    fresh = [r for r in res.values() if r["fresh"]]
    agg = {"ref": ref_table(res), "test": test_table(res), "gamed": gamed_table(res),
           "calls": {"fresh": len(fresh), "usd": round(sum(r["cost"] for r in fresh), 4), "ai_rows": sum(r["ai"] for r in res.values()), "rows": len(res)}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(agg, indent=1))
    print(json.dumps(agg["calls"]), json.dumps(agg["ref"]))


if __name__ == "__main__":
    main()
