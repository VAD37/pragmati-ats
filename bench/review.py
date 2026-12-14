"""Reviewer metrics on saved bench pairs (no model calls, no tuning). Ids and aggregates only.

uv run python bench/review.py e0 e1 e2 [--split test]   -> prints a JSON-backed table, writes results/review_<engine>_<split>.json
Metrics: Spearman pooled and per JD, top-5/top-10 overlap with silver per JD, band agreement, wrong_placement recall,
precision/recall for wrong_placement, junior, bad_fit and 'score >= 55' as the positive class, all for all CVs and VI only.
"""
import argparse, json, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bench.run import RES, BAND, spearman  # noqa: E402


def topk(sub, key, k):
    return {p["cv"] for p in sorted(sub, key=lambda p: (-p[key], p["cv"]))[:k]}


def prf(pairs, pos_s, pos_p):
    tp = sum(1 for p in pairs if pos_s(p) and pos_p(p)); fp = sum(1 for p in pairs if not pos_s(p) and pos_p(p)); fn = sum(1 for p in pairs if pos_s(p) and not pos_p(p))
    return {"n_silver": tp + fn, "n_pred": tp + fp, "precision": round(tp / (tp + fp), 3) if tp + fp else None, "recall": round(tp / (tp + fn), 3) if tp + fn else None}


def metrics(pairs):
    per, o5, o10 = {}, {}, {}
    n_cv = len({p["cv"] for p in pairs})
    for jd in sorted({p["jd"] for p in pairs}):
        sub = [p for p in pairs if p["jd"] == jd]
        per[jd] = spearman([p["silver"] for p in sub], [p["score"] for p in sub])
        o5[jd] = len(topk(sub, "silver", 5) & topk(sub, "score", 5)); o10[jd] = len(topk(sub, "silver", 10) & topk(sub, "score", 10)) if len(sub) >= 10 else None
    wp = [p for p in pairs if p["sbucket"] == "wrong_placement"]
    cls = {b: prf(pairs, lambda p, b=b: p["sbucket"] == b, lambda p, b=b: p["bucket"] == b) for b in ("wrong_placement", "junior", "bad_fit")}
    cls["score>=55"] = prf(pairs, lambda p: p["silver"] >= 55, lambda p: p["score"] >= 55)
    v = [x for x in per.values() if x is not None]
    return {"n_cv": n_cv, "n_pairs": len(pairs), "spearman": spearman([p["silver"] for p in pairs], [p["score"] for p in pairs]), "spearman_per_jd": per,
            "spearman_worst_jd": min(v) if v else None, "failing_jds_lt_0.7": [j for j, x in per.items() if x is None or x < 0.7],
            "top5_overlap_per_jd": o5, "top5_mean": round(sum(o5.values()) / len(o5), 2),
            "top10_overlap_per_jd": o10, "top10_mean": round(sum(x for x in o10.values() if x is not None) / max(1, sum(x is not None for x in o10.values())), 2),
            "band_agreement": round(sum(BAND[p["sbucket"]] == p["band"] for p in pairs) / len(pairs), 3),
            "wp_recall": round(sum(p["bucket"] == "wrong_placement" for p in wp) / len(wp), 3) if wp else None, "wp_n": len(wp), "classes": cls,
            "random_top5_expected": round(5 * 5 / n_cv, 2), "random_top10_expected": round(10 * 10 / n_cv, 2)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("tags", nargs="+"); ap.add_argument("--split", default="test"); a = ap.parse_args()
    for t in a.tags:
        pairs = json.loads((RES / f"pairs_{t}_{a.split}.json").read_text())
        out = {"tag": t, "split": a.split, "all": metrics(pairs), "vi": metrics([p for p in pairs if p["vi"]])}
        (RES / f"review_{t}_{a.split}.json").write_text(json.dumps(out, indent=1))
        m, v = out["all"], out["vi"]
        print(f"{t}/{a.split} rho={m['spearman']} worst={m['spearman_worst_jd']} fail={m['failing_jds_lt_0.7']} band={m['band_agreement']} wp={m['wp_recall']} "
              f"top5={m['top5_mean']}(rand {m['random_top5_expected']}) top10={m['top10_mean']}(rand {m['random_top10_expected']}) | VI rho={v['spearman']} band={v['band_agreement']} wp={v['wp_recall']}")
        print("   classes:", {k: (c["precision"], c["recall"]) for k, c in m["classes"].items()})
