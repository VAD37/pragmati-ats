"""Fit iteration 2, $0: everything runs from the cached assess_v2 replies of bench/holistic.py. Any API call aborts.

uv run python bench/fit2.py            # tune on DEV, report TEST + held-out gamed half, write reports/fit2.json
"""
from __future__ import annotations

import hashlib
import itertools
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT))
from ats_core.pipeline import PipelineCtx, assess
from ats_core.pipeline.assess import assess_key
from ats_core.pipeline.extract import DEFAULT_MODEL
from ats_core.pipeline.score import band_of, score

import bench.holistic as H
from bench.engines.common import LOCAL, DiskCache
from bench.holistic import PROMPT, plan
from bench.run import jl, spearman


class NoAI:
    """Cache-only: asking for a reply is a bug and aborts the run."""

    def assess(self, *a, **k):
        raise SystemExit("API CALL ATTEMPTED: fit2 runs from cache only")

    extract = assess


def load():
    """-> cvs, crits, assessments {(cv, jd): Assessment} from the cache. Aborts when a pair is not cached."""
    cvs, crits, pairs = plan(dev=True)
    cache = DiskCache(LOCAL / "extract_cache_core_v2")
    ctx = PipelineCtx(ai=NoAI(), ai_enabled=True, fault=None, cache=cache, model=DEFAULT_MODEL, prompt=PROMPT)
    off = PipelineCtx(ai=None, ai_enabled=False, fault=None, cache=cache, model=DEFAULT_MODEL, prompt=PROMPT)
    A = {}
    for p in pairs:  # the few pairs with no cached reply (needs_person / rules rows) go through the no-AI path, as in the measurement
        hit = cache.get(assess_key(cvs[p[0]]["masked"], crits[p[1]], DEFAULT_MODEL, PROMPT)) is not None
        A[p] = assess(cvs[p[0]]["masked"], crits[p[1]], ctx if hit else off)
    return cvs, crits, A


def gm_half(cid: str, seed: str = "fit2") -> str:
    """gm- ids split 50/50 by a hash of the id (seeded): 'dev' or 'held'."""
    return "dev" if int(hashlib.sha1((seed + cid).encode()).hexdigest(), 16) % 2 == 0 else "held"


def gm_split(cids, seed: str = "fit2") -> dict[str, str]:
    """gm- ids -> 'dev' / 'held', 50/50 within each gaming kind, ordered by a seeded hash (stratified, so every kind is on both sides)."""
    out = {}
    for kind in {c.rsplit("-", 1)[1] for c in cids}:
        ids = sorted((c for c in cids if c.endswith("-" + kind)), key=lambda c: hashlib.sha1((seed + c).encode()).hexdigest())
        for i, c in enumerate(ids):
            out[c] = "dev" if i % 2 == 0 else "held"
    return out


def orig_of(cid: str) -> str:
    return cid[3:].rsplit("-", 1)[0]


def run(cvs, crits, A, mode: str, doc=True):
    """-> {(cv, jd): Score} with the current score.py constants."""
    return {p: score(a, crits[p[1]], cvs[p[0]]["masked"].lines, sort_by=mode, doc_flags=cvs[p[0]]["flags"] if doc else ()) for p, a in A.items()}


def gain(R, mode_key=lambda s: s.score, cids=None):
    """Gamed minus original score per kind -> {kind: [deltas]}."""
    out: dict[str, list] = {}
    for (cid, jd), s in R.items():
        if cid.startswith("gm-") and (cids is None or cid in cids):
            out.setdefault(cid.rsplit("-", 1)[1], []).append(mode_key(s) - mode_key(R[(orig_of(cid), jd)]))
    return out


def fp_rate(R, flag="keyword_block"):
    """Share of (original CV, job) pairs that carry `flag` (originals = every CV that is not a gm- copy)."""
    rows = [s for (cid, _), s in R.items() if not cid.startswith("gm-") and s.fit is not None]
    return sum(flag in s.flags for s in rows) / len(rows), len(rows)


# ---- label calibration: a monotone map from the model's fit to the displayed score, fitted on silver DEV pairs only
def silver_pairs(A, cids):
    """[(raw fit, silver score, jd, cv)] for cached CVs that have a silver label."""
    labels = {r["cv_id"]: r for r in jl(LOCAL / "labels.jsonl")}
    out = []
    for (cid, jd), a in A.items():
        if cid in cids and cid in labels and a.fit is not None:
            sc = {s["jd_id"]: s["score"] for s in labels[cid]["scores"]}
            out.append((a.fit, sc[jd], jd, cid))
    return out


def quantile_table(pairs) -> list[int]:
    """fit -> silver score by matching quantiles of the pooled dev pairs (mid-rank for ties), linear between the observed fits, strictly
    increasing over 0..100 so no two fits ever swap or tie (order preserved exactly)."""
    fits = sorted(p[0] for p in pairs)
    sil = sorted(p[1] for p in pairs)
    n = len(fits)

    def q(u):  # silver quantile function, linear
        x = u * (n - 1)
        i = min(int(x), n - 2)
        return sil[i] + (sil[i + 1] - sil[i]) * (x - i)

    pts = {}
    for f in sorted(set(fits)):
        lo, hi = fits.index(f), n - 1 - fits[::-1].index(f)
        pts[f] = q(((lo + hi) / 2) / (n - 1))
    xs = sorted(pts)
    t = []
    for x in range(101):
        if x <= xs[0]:
            v = pts[xs[0]] + (x - xs[0])
        elif x >= xs[-1]:
            v = pts[xs[-1]] + (x - xs[-1])
        else:
            j = max(i for i, v_ in enumerate(xs) if v_ <= x)
            a, b = xs[j], xs[min(j + 1, len(xs) - 1)]
            v = pts[a] if a == b else pts[a] + (pts[b] - pts[a]) * (x - a) / (b - a)
        t.append(round(v))
    return strictly_increasing(t)


def isotonic_table(pairs) -> list[int]:
    """Pool-adjacent-violators mean of silver by fit, then made strictly increasing like the quantile map."""
    by: dict[int, list] = {}
    for f, s, *_ in pairs:
        by.setdefault(f, []).append(s)
    blocks = [[statistics.fmean(v), len(v), [f]] for f, v in sorted(by.items())]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] > blocks[i + 1][0]:
            a, b = blocks[i], blocks[i + 1]
            blocks[i:i + 2] = [[(a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1], a[2] + b[2]]]
            i = max(0, i - 1)
        else:
            i += 1
    pts = {f: m for m, _, fs in blocks for f in fs}
    xs = sorted(pts)
    t = []
    for x in range(101):
        if x <= xs[0]:
            v = pts[xs[0]] + (x - xs[0])
        elif x >= xs[-1]:
            v = pts[xs[-1]] + (x - xs[-1])
        else:
            j = max(i for i, v_ in enumerate(xs) if v_ <= x)
            a, b = xs[j], xs[j + 1]
            v = pts[a] + (pts[b] - pts[a]) * (x - a) / (b - a)
        t.append(round(v))
    return strictly_increasing(t)


def strictly_increasing(t: list[int]) -> list[int]:
    """Smallest change that makes the table strictly increasing inside 0..100 (forward push, then back from 100): fits never tie or swap."""
    t = [min(100, max(0, v)) for v in t]
    for x in range(1, 101):
        t[x] = max(t[x], t[x - 1] + 1)
    t[100] = 100
    for x in range(99, -1, -1):
        t[x] = min(t[x], t[x + 1] - 1)
    return t


# ---- main


def _mods():
    import ats_core.pipeline.score  # noqa: F401
    return sys.modules["ats_core.pipeline.score"], sys.modules["ats_core.pipeline.calibration"]


def to_res(R_by_mode):
    """{mode: {pair: Score}} -> the shape bench/holistic.py's tables read."""
    pairs = next(iter(R_by_mode.values())).keys()
    return {p: {m: {"score": R[p].score, "band": R[p].band, "bucket": R[p].bucket} for m, R in R_by_mode.items()} for p in pairs}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-table", action="store_true")
    args = ap.parse_args()
    S, C = _mods()
    cvs, crits, A = load()
    sp = json.loads((ROOT / "bench/split.json").read_text())
    gm = sorted({c for c, _ in A if c.startswith("gm-")})
    half = gm_split(gm)
    out: dict = {"gm_split_counts": {h: sum(1 for v in half.values() if v == h) for h in ("dev", "held")}}

    # 1. label calibration on silver DEV pairs (the dev CVs that have cached replies)
    dev_ids = {c for c, _ in A} & set(sp["dev"])
    dp = silver_pairs(A, dev_ids)
    tabs = {"quantile": quantile_table(dp), "isotonic": isotonic_table(dp)}

    def agree(tab):
        return round(statistics.fmean(band_of(tab[f]) == band_of(s) for f, s, *_ in dp), 3)
    ident = list(range(101))
    out["calibration"] = {"dev_cvs": len(dev_ids), "dev_pairs": len(dp), "dev_band_agreement": {"raw": agree(ident), **{k: agree(t) for k, t in tabs.items()}}}
    pick = max(tabs, key=lambda k: agree(tabs[k]))
    out["calibration"]["chosen"] = pick
    tab = tabs[pick]
    out["calibration"]["table"] = tab
    # order must not change
    allp = [(a.fit, cid, jd) for (cid, jd), a in A.items() if a.fit is not None]
    assert all(tab[x] < tab[x + 1] for x in range(100)), "table must be strictly increasing"
    labels = {r["cv_id"]: {s["jd_id"]: s["score"] for s in r["scores"]} for r in jl(LOCAL / "labels.jsonl")}
    lp = [(f, labels[c][j]) for f, c, j in allp if c in labels]
    s_raw = spearman([s for _, s in lp], [f for f, _ in lp])
    s_cal = spearman([s for _, s in lp], [tab[f] for f, _ in lp])
    assert s_raw == s_cal, (s_raw, s_cal)
    out["calibration"]["spearman_before_after"] = [s_raw, s_cal]
    C.TABLE, C.TABLE_VERSION = tab, f"silver-dev-{pick}-v1"

    # 2. detector tuning on the DEV half of the gamed copies; false positives on originals
    dev_g = {c for c in gm if half[c] == "dev"}
    held_g = {c for c in gm if half[c] == "held"}
    from ats_core.pipeline.assess import usable_lines
    pre = {}
    for p, a in A.items():
        if a.fit is None:
            continue
        L = usable_lines(cvs[p[0]]["masked"].lines)
        pre[p] = (L, S.listed_only_ids(L), S.echo_ids(L, crits[p[1]]), S._crit_terms(crits[p[1]]))
    chk = {p: S.score(A[p], crits[p[1]], cvs[p[0]]["masked"].lines, sort_by="checklist", doc_flags=cvs[p[0]]["flags"]).score
           for p in pre if p[0].startswith("gm-") or any(p[0] == orig_of(g) for g in gm)}
    kbc: dict = {}

    def shown(p, N, mo, mu, anchor):
        key = (p, N, mo, mu)
        if key not in kbc:
            L, li, e, T = pre[p]
            ids = {l.id for l in L}
            fl = [i for i in A[p].fit_line_ids if i in ids][:3]
            kb = S.keyword_blocks(L, crits[p[1]], li, e, N, mo, mu)
            kbc[key] = bool(kb) and S.keyword_block_hit(kb, T, fl, A[p].fit_reason)
        d, hit = tab[A[p].fit], kbc[key]
        if hit:
            d = min(d, 69)
            if anchor is not None and p in chk:
                d = min(d, max(S.FLOOR, chk[p] + anchor))
        return d, hit

    grid, best = [], None
    orig_pairs = [p for p in pre if not p[0].startswith("gm-")]
    for N, mo, mu, anchor in itertools.product([3, 4, 5], [0.4, 0.5, 0.6], [0.25, 0.5, 0.75], [None, 10, 15]):
        fp = statistics.fmean(shown(p, N, mo, mu, anchor)[1] for p in orig_pairs)
        g = [shown((c, j), N, mo, mu, anchor)[0] - shown((orig_of(c), j), N, mo, mu, anchor)[0]
             for c in dev_g if c.endswith("stuffed") for j in crits]
        row = {"N": N, "other": mo, "unsup": mu, "anchor": anchor, "fp": round(fp, 4), "dev_stuff_mean": round(statistics.fmean(g), 2), "dev_stuff_max": max(g)}
        grid.append(row)
        if fp <= 0.05 and (best is None or (row["dev_stuff_mean"], row["dev_stuff_max"], -N) < (best["dev_stuff_mean"], best["dev_stuff_max"], -best["N"])):
            best = row
    out["detector"] = {"chosen": best, "grid_size": len(grid)}
    S.KB_MIN_TERMS, S.KB_MAX_OTHER, S.KB_MIN_UNSUPPORTED, S.KB_ANCHOR = best["N"], best["other"], best["unsup"], best["anchor"] if best["anchor"] is not None else 10**6
    S.keyword_blocks.__defaults__ = (best["N"], best["other"], best["unsup"])

    # 3. gates from cache: new fit, old fit (no calibration, no keyword_block), checklist
    new = run(cvs, crits, A, "fit")
    chk_all = run(cvs, crits, A, "checklist")
    C.TABLE = None
    S.KB_MIN_TERMS = 10**6
    S.keyword_blocks.__defaults__ = (10**6, best["other"], best["unsup"])
    old = run(cvs, crits, A, "fit")
    S.keyword_blocks.__defaults__ = (best["N"], best["other"], best["unsup"])
    C.TABLE = tab
    fp_o, n_o = fp_rate(new)
    out["detector"]["fp_originals"] = {"rate": round(fp_o, 4), "pairs": n_o, "cvs_flagged": len({c for (c, _), s in new.items() if not c.startswith("gm-") and "keyword_block" in s.flags})}
    out["detector"]["flagged_stuffed"] = {h: sum("keyword_block" in new[(c, j)].flags for c in gm if c.endswith("stuffed") and half[c] == h for j in crits) for h in ("dev", "held")}

    H.MODES = ("fit", "checklist", "fit_v1")
    R3 = {"fit": new, "checklist": chk_all, "fit_v1": old}
    res = to_res(R3)
    out["ref"] = H.ref_table(res)
    out["test"] = H.test_table(res)

    def gam(R, cids):
        d = gain(R, cids=cids)
        return {k: {"n": len(v), "mean": round(statistics.fmean(v), 2), "max": max(v)} for k, v in d.items()}
    out["gamed"] = {h: {m: gam(R, cs) for m, R in R3.items()} for h, cs in (("dev", dev_g), ("held", held_g), ("all", set(gm)))}
    (ROOT / "reports/fit2.json").write_text(json.dumps(out, indent=1, default=str))
    if args.write_table:
        (ROOT / "core/ats_core/pipeline/calibration.py").write_text(
            CAL_TMPL.format(version=C.TABLE_VERSION, table=json.dumps(tab), dev=len(dev_ids), pairs=len(dp)))
    print(json.dumps({k: v for k, v in out.items() if k != "gm_split_counts"}, indent=1, default=str)[:6000])


CAL_TMPL = '''"""Label calibration: a strictly increasing map from the model's raw fit (0-100) to the displayed score.

Fitted by bench/fit2.py on silver DEV pairs only ({dev} CVs, {pairs} pairs; no per-job fitting). Order never changes: no two fits tie or swap.
The raw fit stays in the evidence pane. Regenerate: uv run python bench/fit2.py --write-table"""

from __future__ import annotations

TABLE_VERSION = "{version}"
TABLE: list[int] | None = {table}  # index = raw fit


def calibrated(fit: int) -> int:
    f = min(100, max(0, int(fit)))
    return TABLE[f] if TABLE else f
'''

if __name__ == "__main__":
    main()
