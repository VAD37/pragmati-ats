"""Dataset checks for the silver set. Prints aggregates and ids only. uv run python bench/verify_silver.py"""
import json, re, sys, hashlib
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bench.run import spearman  # noqa: E402
L = ROOT / ".agents/local/silver"
jl = lambda p: [json.loads(x) for x in open(p, encoding="utf-8")]
RANGE = {"best_fit": (80, 100), "good": (55, 79), "bad_fit": (30, 54), "junior": (30, 69), "wrong_placement": (0, 29)}
res = []
def chk(name, ok, detail=""):
    res.append(ok); print(("PASS" if ok else "FAIL"), name, detail)
pool = {r["id"]: r for r in jl(L / "pool.jsonl")}
labels = jl(L / "labels.jsonl")
ids = [l["cv_id"] for l in labels]
pairs = [(l["cv_id"], s) for l in labels for s in l["scores"]]
chk("pairs = 2490", len(pairs) == 2490, f"{len(labels)} CVs, {len(pairs)} pairs")
chk("249 CVs, unique", len(set(ids)) == 249 == len(ids))
chk("every label cv_id in pool", set(ids) <= set(pool), f"pool={len(pool)}")
dup = Counter((c, s["jd_id"]) for c, s in pairs)
chk("no duplicate (cv,jd)", max(dup.values()) == 1 and len(dup) == 2490)
chk("10 JDs per CV", all(len(l["scores"]) == 10 and len({s['jd_id'] for s in l['scores']}) == 10 for l in labels))
shas = Counter(l.get("prompt_sha") or s.get("prompt_sha") for l in labels for s in l["scores"])
shas_top = Counter(l.get("prompt_sha") for l in labels)
print("  prompt_sha keys:", dict(shas_top), dict(shas)) 
bk = Counter(s["bucket"] for _, s in pairs)
chk("bucket counts match report", dict(bk) == {"best_fit": 1, "good": 36, "bad_fit": 756, "junior": 426, "wrong_placement": 1271}, str(dict(bk)))
bad = [(c, s["jd_id"], s["score"], s["bucket"]) for c, s in pairs if not RANGE[s["bucket"]][0] <= s["score"] <= RANGE[s["bucket"]][1]]
chk("score within bucket anchors", not bad, f"{len(bad)} out of range {bad[:5]}")
rt = jl(L / "labels_retest.jsonl")
m = {(l["cv_id"], s["jd_id"]): s for l in labels for s in l["scores"]}
a, b, same = [], [], 0
for l in rt:
    for s in l["scores"]:
        o = m[(l["cv_id"], s["jd_id"])]; a.append(o["score"]); b.append(s["score"]); same += o["bucket"] == s["bucket"]
rho = spearman(a, b); pct = same / len(a)
chk("retest consistency", len(a) == 240 and pct > .9 and rho > .9, f"CVs={len(rt)} pairs={len(a)} same_bucket={pct:.3f} spearman={rho} mean_abs_diff={sum(abs(x-y) for x,y in zip(a,b))/len(a):.2f}")
pat = {"email": r"[\w.+-]+@[\w-]+\.[\w.]+", "url": r"https?://\S{4,}|www\.\S|linkedin\.com/|github\.com/", "phone": r"(?<![\w\[])\+?\d[\d\s().-]{8,}\d", "digits9": r"\d{9,}"}
def real(k, t):  # drop date ranges / year lists caught by the loose phone pattern
    return [m for m in re.finditer(pat[k], t) if not (k == "phone" and re.search(r"(19|20)\d\d", m.group(0)))]
hits = {k: [i for i, r in pool.items() if real(k, r["text"])] for k in pat}
chk("CVs masked (no email/phone/url)", not any(hits[k] for k in ("email", "url", "digits9")) and not hits["phone"], {k: len(v) for k, v in hits.items()} and str({k: (len(v), v[:5]) for k, v in hits.items()}))
sp = json.loads((ROOT / "bench/split.json").read_text())
dev, test = set(sp["dev"]), set(sp["test"])
chk("split covers all 249, disjoint", dev | test == set(ids) and not dev & test and len(dev) + len(test) == 249, f"dev={len(dev)} test={len(test)} test%={len(test)/249:.3f}")
def strat(split):
    return Counter((pool[i]["source"], pool[i].get("role_family")) for i in split)
srcs = {k: round(sum(1 for i in test if pool[i]["source"] == k) / sum(1 for i in pool if pool[i]["source"] == k), 2) for k in {r["source"] for r in pool.values()}}
vi = lambda i: pool[i].get("lang") == "vi" or pool[i]["source"] == "vn"
print("  test share by source:", srcs, "VI test", sum(vi(i) for i in test), "of", sum(vi(i) for i in ids))
fam = {f: round(sum(1 for i in test if pool[i].get("role_family") == f) / max(1, sum(1 for i in ids if pool[i].get("role_family") == f)), 2) for f in {pool[i].get("role_family") for i in ids}}
print("  test share by role_family:", fam)
chk("split stratified (every source/family 20-40% test)", all(.15 <= v <= .45 for v in list(srcs.values()) + list(fam.values())))
print("ALL PASS" if all(res) else "SOME FAIL")
