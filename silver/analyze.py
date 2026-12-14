"""Aggregate the silver labels into public-safe numbers (no CV text, no quotes, no ids).

Usage: $PY -I silver/analyze.py  -> writes silver/report-data.json and prints a summary.
"""
import importlib, collections, json, os, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
score = importlib.import_module("score")

D = score.D


def src(cv_id):
    return {"pub": "public", "vn-": "vietnamese", "fx-": "fixture"}.get(cv_id[:3], "other")


def main():
    labels = score.read_jsonl(os.path.join(D, "labels.jsonl"))
    retest = score.read_jsonl(os.path.join(D, "labels_retest.jsonl"))
    cost = score.read_jsonl(os.path.join(D, "cost.jsonl"))
    pool = {r["id"]: r for r in score.read_jsonl(os.path.join(D, "pool.jsonl"))}
    by_id = {l["cv_id"]: l for l in labels}

    buckets = collections.Counter()
    per_jd = collections.defaultdict(collections.Counter)
    scores_by_src = collections.defaultdict(list)
    best_by_src = collections.Counter()
    fam_vs_bucket = collections.defaultdict(collections.Counter)
    for l in labels:
        s_ = src(l["cv_id"])
        fam = pool.get(l["cv_id"], {}).get("role_family") or l.get("profile", {}).get("role_family", "?")
        for s in l["scores"]:
            buckets[s["bucket"]] += 1
            per_jd[s["jd_id"]][s["bucket"]] += 1
            scores_by_src[s_].append(s["score"])
            fam_vs_bucket[fam][s["bucket"]] += 1
        best_by_src[s_] += max(s["score"] for s in l["scores"]) >= 80

    # test-retest
    pairs = []
    for r in retest:
        a = by_id.get(r["cv_id"])
        if not a:
            continue
        am = {s["jd_id"]: s for s in a["scores"]}
        for s in r["scores"]:
            if s["jd_id"] in am:
                pairs.append((am[s["jd_id"]], s))
    rt = {}
    if pairs:
        diffs = [abs(x["score"] - y["score"]) for x, y in pairs]
        rt = {"cvs": len({r["cv_id"] for r in retest}), "pairs": len(pairs),
              "bucket_agreement": round(sum(x["bucket"] == y["bucket"] for x, y in pairs) / len(pairs), 3),
              "mean_abs_score_diff": round(statistics.mean(diffs), 2),
              "share_within_10": round(sum(d <= 10 for d in diffs) / len(diffs), 3)}
        rx = _ranks([x["score"] for x, _ in pairs]); ry = _ranks([y["score"] for _, y in pairs])
        rt["spearman"] = round(statistics.correlation(rx, ry), 3)

    ok = [c for c in cost if c.get("usd") is not None and c.get("output_tokens")]
    usd = sum(c["usd"] for c in cost if c.get("usd"))
    n_cv = len(labels)
    c = {"total_usd_all_calls": round(usd, 2), "calls": len(cost), "ok_calls_with_usage": len(ok),
         "usd_per_cv": round(usd / max(n_cv + len(retest), 1), 4),
         "usd_per_pair": round(usd / max((n_cv + len(retest)) * 10, 1), 5),
         "usd_per_1000_cvs_x10_jds": round(usd / max(n_cv + len(retest), 1) * 1000, 0),
         "mean_input_tokens": round(statistics.mean(x["input_tokens"] for x in ok)) if ok else None,
         "mean_cache_read_tokens": round(statistics.mean(x["cache_read_input_tokens"] for x in ok)) if ok else None,
         "mean_output_tokens": round(statistics.mean(x["output_tokens"] for x in ok)) if ok else None,
         "median_latency_s": round(statistics.median(x["latency_s"] for x in ok), 1) if ok else None}

    src_n = collections.Counter(src(l["cv_id"]) for l in labels)
    out = {"cvs_labelled": n_cv, "pairs": sum(buckets.values()), "cvs_by_source": src_n,
           "buckets": buckets, "per_jd": {k: dict(v) for k, v in sorted(per_jd.items())},
           "score_by_source": {k: {"n": len(v), "mean": round(statistics.mean(v), 1), "median": statistics.median(v)}
                               for k, v in scores_by_src.items()},
           "share_cvs_with_any_score_ge_80": {k: round(best_by_src[k] / src_n[k], 3) for k in src_n},
           "pool_family_vs_bucket": {k: dict(v) for k, v in sorted(fam_vs_bucket.items())},
           "retest": rt, "cost": c, "model": sorted({l.get("model", "?") for l in labels}),
           "prompt_sha": sorted({l.get("prompt_sha", "?") for l in labels})}
    json.dump(out, open(os.path.join(score.HERE, "report-data.json"), "w"), indent=2, default=dict)
    print(json.dumps(out, indent=1, default=dict))


def _ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v); i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


if __name__ == "__main__":
    main()
