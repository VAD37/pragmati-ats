"""Fallback (rules-only, E0) vs AI (E2 cached replies) against silver. No model calls; reads saved pairs only.

uv run python bench/fallback_vs_ai.py [--reps 20] [--seed 7] [--write-json]
Needs results/pairs_e0_{dev,test}.json and pairs_e2_{dev,test}.json from `bench/run.py --engine e0|e2` at the commit that built the E2 caches.
E2 pairs that fell back to rules (key outage) are detected by the reason text ('N years <role>') and dropped from AI-side fits.
Ids and aggregates only are printed; CV text never leaves .agents/local/silver/.
"""
import argparse, bisect, json, random, re, sys
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bench.run import RES, BAND, spearman  # noqa: E402
from bench.review import metrics  # noqa: E402

FAM = {"jd-01": "backend", "jd-02": "backend", "jd-08": "backend", "jd-09": "backend", "jd-03": "fullstack", "jd-05": "fullstack",
       "jd-10": "fullstack", "jd-04": "frontend", "jd-06": "mobile", "jd-07": "data"}
RULES_REASON = re.compile(r"\d+ years? [^(\s]")  # rules path names the role after years; the AI path does not


def load(tag, split):
    return json.loads((RES / f"pairs_{tag}_{split}.json").read_text())


def src(cv):
    return "fixture" if cv.startswith("fx-") else "vn" if cv.startswith("vn-") else "public"


def small(m):
    return {"rho": m["spearman"], "worst_jd": m["spearman_worst_jd"], "band": m["band_agreement"], "wp": m["wp_recall"], "top5": m["top5_mean"], "top10": m["top10_mean"]}


def part1_2(e0, e2):
    out = {"all": {"e0": small(metrics(e0)), "e2": small(metrics(e2))},
           "vi": {"e0": small(metrics([p for p in e0 if p["vi"]])), "e2": small(metrics([p for p in e2 if p["vi"]]))}, "per_jd": {}, "by_family": {}, "by_source": {}, "errors": {}}
    for jd in sorted({p["jd"] for p in e0}):
        a, b = [p for p in e0 if p["jd"] == jd], [p for p in e2 if p["jd"] == jd]
        out["per_jd"][jd] = {"family": FAM[jd], "e0": spearman([p["silver"] for p in a], [p["score"] for p in a]), "e2": spearman([p["silver"] for p in b], [p["score"] for p in b])}
    for fam in sorted(set(FAM.values())):
        a, b = [p for p in e0 if FAM[p["jd"]] == fam], [p for p in e2 if FAM[p["jd"]] == fam]
        wa, wb = [p for p in a if p["sbucket"] == "wrong_placement"], [p for p in b if p["sbucket"] == "wrong_placement"]
        out["by_family"][fam] = {"n": len(a), "e0_rho": spearman([p["silver"] for p in a], [p["score"] for p in a]), "e2_rho": spearman([p["silver"] for p in b], [p["score"] for p in b]),
                                 "e0_band": round(sum(BAND[p["sbucket"]] == p["band"] for p in a) / len(a), 3), "e2_band": round(sum(BAND[p["sbucket"]] == p["band"] for p in b) / len(b), 3),
                                 "e0_wp": round(sum(p["bucket"] == "wrong_placement" for p in wa) / max(1, len(wa)), 3), "e2_wp": round(sum(p["bucket"] == "wrong_placement" for p in wb) / max(1, len(wb)), 3)}
    for s in ("fixture", "public", "vn"):
        a, b = [p for p in e0 if src(p["cv"]) == s], [p for p in e2 if src(p["cv"]) == s]
        if len(a) < 30: continue
        wa, wb = [p for p in a if p["sbucket"] == "wrong_placement"], [p for p in b if p["sbucket"] == "wrong_placement"]
        out["by_source"][s] = {"n_cv": len({p["cv"] for p in a}), "e0_rho": spearman([p["silver"] for p in a], [p["score"] for p in a]), "e2_rho": spearman([p["silver"] for p in b], [p["score"] for p in b]),
                               "e0_band": round(sum(BAND[p["sbucket"]] == p["band"] for p in a) / len(a), 3), "e2_band": round(sum(BAND[p["sbucket"]] == p["band"] for p in b) / len(b), 3),
                               "e0_wp": round(sum(p["bucket"] == "wrong_placement" for p in wa) / max(1, len(wa)), 3), "e2_wp": round(sum(p["bucket"] == "wrong_placement" for p in wb) / max(1, len(wb)), 3)}
    # abstract error patterns
    sb = defaultdict(list)
    for p in e0: sb[p["sbucket"]].append(p)
    out["errors"]["rules_bucket_by_silver_bucket"] = {k: dict(Counter(p["bucket"] for p in v)) for k, v in sb.items()}
    out["errors"]["rules_mean_score_by_silver_bucket"] = {k: round(sum(p["score"] for p in v) / len(v), 1) for k, v in sb.items()}
    out["errors"]["silver_mean_by_bucket"] = {k: round(sum(p["silver"] for p in v) / len(v), 1) for k, v in sb.items()}
    m2 = {(p["cv"], p["jd"]): p for p in e2}
    out["errors"]["e2_mean_score_by_silver_bucket"] = {k: round(sum(m2[(p["cv"], p["jd"])]["score"] for p in v) / len(v), 1) for k, v in sb.items()}
    wp = sb["wrong_placement"]
    out["errors"]["wp_rules_score_ge_45"] = round(sum(p["score"] >= 45 for p in wp) / len(wp), 3)
    out["errors"]["wp_e2_score_ge_45"] = round(sum(m2[(p["cv"], p["jd"])]["score"] >= 45 for p in wp) / len(wp), 3)
    out["errors"]["rules_pairs_at_floor_29_30"] = round(sum(p["score"] in (29, 30) for p in e0) / len(e0), 3)
    out["errors"]["rules_score_ge_55_pairs"] = sum(p["score"] >= 55 for p in e0)
    out["errors"]["e2_score_ge_55_pairs"] = sum(p["score"] >= 55 for p in e2)
    rank_pairs = defaultdict(list)  # silver >= 55 pairs: where do rules put them
    out["errors"]["silver_ge_55_n"] = sum(p["silver"] >= 55 for p in e0)
    out["errors"]["silver_ge_55_rules_below_45"] = sum(p["silver"] >= 55 and p["score"] < 45 for p in e0)
    out["errors"]["silver_ge_55_e2_below_45"] = sum(p["silver"] >= 55 and m2[(p["cv"], p["jd"])]["score"] < 45 for p in e0)
    out["errors"]["rules_minus_silver_mean_by_family"] = {f: round(sum(p["score"] - p["silver"] for p in e0 if FAM[p["jd"]] == f) / sum(1 for p in e0 if FAM[p["jd"]] == f), 1) for f in sorted(set(FAM.values()))}
    return out


def make_calibrator(dev0, dev2):
    """per job: rules score -> AI score at the same quantile, fitted on dev only (real AI pairs only)."""
    cal = {}
    for jd in sorted({p["jd"] for p in dev0}):
        r = sorted(p["score"] for p in dev0 if p["jd"] == jd)
        a = sorted(p["score"] for p in dev2 if p["jd"] == jd)
        cal[jd] = (r, a)

    def f(jd, s):
        r, a = cal[jd]
        lo, hi = bisect.bisect_left(r, s), bisect.bisect_right(r, s)
        q = (lo + hi) / 2 / len(r)  # midrank quantile
        x = q * (len(a) - 1)
        i = min(int(x), len(a) - 2)
        return a[i] + (a[i + 1] - a[i]) * (x - i)
    return f


def topk(items, k):  # items: (cv, key)
    return {c for c, _ in sorted(items, key=lambda t: (-t[1], t[0]))[:k]}


def mixed(e0, e2, cal, fracs, reps, seed):
    m0 = {(p["cv"], p["jd"]): p["score"] for p in e0}
    m2 = {(p["cv"], p["jd"]): p["score"] for p in e2}
    sil = {(p["cv"], p["jd"]): p["silver"] for p in e0}
    cvs = sorted({p["cv"] for p in e0}); jds = sorted({p["jd"] for p in e0}); n = len(cvs)
    rng = random.Random(seed); res = {}
    for f in fracs:
        acc = defaultdict(list)
        for _ in range(reps):
            fb = set(rng.sample(cvs, round(f * n)))
            for strat in ("raw", "calibrated", "split"):
                rh, t5, t10, xd, nx, rs10, rs_sil10, bias = [], [], [], 0, 0, 0, 0, []
                for jd in jds:
                    sc = []
                    for c in cvs:
                        if c in fb:
                            s = m0[(c, jd)]
                            s = cal(jd, s) if strat == "calibrated" else s - 1000 if strat == "split" else s
                        else:
                            s = m2[(c, jd)]
                        sc.append((c, s))
                    d = dict(sc)
                    rh.append(spearman([sil[(c, jd)] for c in cvs], [d[c] for c in cvs]))
                    t5.append(len(topk([(c, sil[(c, jd)]) for c in cvs], 5) & topk(sc, 5)))
                    t10.append(len(topk([(c, sil[(c, jd)]) for c in cvs], 10) & topk(sc, 10)))
                    if strat != "split":
                        # cross-engine pair errors: rules-scored vs AI-scored CV with silver gap >= 15
                        for a in fb:
                            for b in cvs:
                                if b in fb: continue
                                g = sil[(a, jd)] - sil[(b, jd)]
                                if abs(g) < 15: continue
                                nx += 1
                                if (g > 0) != (d[a] > d[b]) and d[a] != d[b]: xd += 1
                    top = topk(sc, 10); st = topk([(c, sil[(c, jd)]) for c in cvs], 10)
                    rs10 += len(top & fb); rs_sil10 += len(st & fb)
                acc[strat + "_rho"].append(sum(x for x in rh if x is not None) / len(rh)); acc[strat + "_top5"].append(sum(t5) / len(t5)); acc[strat + "_top10"].append(sum(t10) / len(t10))
                if strat != "split": acc[strat + "_cross_wrong"].append(xd / nx if nx else 0.0)
                acc[strat + "_fb_in_top10_share"].append(rs10 / (10 * len(jds))); acc["silver_fb_in_top10_share"].append(rs_sil10 / (10 * len(jds)))
        res[f] = {k: round(sum(v) / len(v), 3) for k, v in acc.items()}
        res[f]["silver_fb_in_top10_share"] = round(sum(acc["silver_fb_in_top10_share"]) / len(acc["silver_fb_in_top10_share"]), 3)
    return res


def same_engine_pair_error(pairs):  # baseline: share of pairs (silver gap >= 15) ordered wrongly by one engine
    by = defaultdict(list)
    for p in pairs: by[p["jd"]].append(p)
    w = n = 0
    for v in by.values():
        for i, a in enumerate(v):
            for b in v[i + 1:]:
                g = a["silver"] - b["silver"]
                if abs(g) < 15: continue
                n += 1
                if (g > 0) != (a["score"] > b["score"]) and a["score"] != b["score"]: w += 1
    return round(w / n, 3)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--reps", type=int, default=20); ap.add_argument("--seed", type=int, default=7); ap.add_argument("--write-json", action="store_true"); a = ap.parse_args()
    out = {}
    d0, d2 = load("e0", "dev"), load("e2", "dev")
    d2_real = [p for p in d2 if not RULES_REASON.search(p["reason"])]
    out["dev_e2_fallback_pairs_dropped"] = len(d2) - len(d2_real)
    for split in ("test", "dev"):
        e0, e2 = load("e0", split), load("e2", split)
        if split == "dev":  # keep only CVs whose 10 jobs are all real AI pairs
            bad = {p["cv"] for p in e2 if RULES_REASON.search(p["reason"])}
            e0 = [p for p in e0 if p["cv"] not in bad]; e2 = [p for p in e2 if p["cv"] not in bad]
        out[split] = part1_2(e0, e2)
        out[split]["n_cv"] = len({p["cv"] for p in e0}); out[split]["real_ai_pairs"] = len(e2)
        out[split]["pair_error_e0"] = same_engine_pair_error(e0); out[split]["pair_error_e2"] = same_engine_pair_error(e2)
    e0t, e2t = load("e0", "test"), load("e2", "test")
    assert not any(RULES_REASON.search(p["reason"]) for p in e2t), "test E2 contains fallback pairs: use the commit that built the caches"
    cal = make_calibrator(d0, d2_real)
    out["mixed"] = mixed(e0t, e2t, cal, (0.0, 0.1, 0.25, 0.5, 0.75, 1.0), a.reps, a.seed)
    out["cost_per_cv_job_usd"] = json.loads((RES / "e2_test.json").read_text())["cost"]["cold_usd_per_cv_jd"]
    print(json.dumps(out, indent=1))
    if a.write_json: (RES / "fallback_vs_ai.json").write_text(json.dumps(out, indent=1))
