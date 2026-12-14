"""Deterministic dev/test split of labelled CV ids, ~30% test, stratified by job-fit and language. Writes ids only."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / ".agents/local/silver"
OUT = Path(__file__).with_name("split.json")
ORDER = ["best_fit", "good", "junior", "bad_fit", "wrong_placement"]


def fit(label: dict) -> str:
    """Job-fit stratum = best bucket the CV reached over the 10 JDs."""
    bs = {s["bucket"] for s in label["scores"]}
    return next(b for b in ORDER if b in bs)


def lang_of(label: dict, src: str) -> str:
    return "vi" if label["profile"].get("lang") == "vi" or src == "vn" else "other"


def build() -> dict:
    pool = {json.loads(x)["id"]: json.loads(x) for x in open(LOCAL / "pool.jsonl", encoding="utf-8")}
    labels = [json.loads(x) for x in open(LOCAL / "labels.jsonl", encoding="utf-8")]
    strata = defaultdict(list)
    for lb in labels:
        strata[(fit(lb), lang_of(lb, pool[lb["cv_id"]]["source"]))].append(lb["cv_id"])
    dev, test = [], []
    for key in sorted(strata):
        ids = sorted(strata[key], key=lambda i: hashlib.sha1(i.encode()).hexdigest())
        n_test = round(len(ids) * 0.3)
        test += ids[:n_test]
        dev += ids[n_test:]
    return {"dev": sorted(dev), "test": sorted(test), "strata": {f"{a}/{b}": len(v) for (a, b), v in sorted(strata.items())}}


if __name__ == "__main__":
    prev = json.loads(OUT.read_text()) if OUT.exists() else None
    new = build()
    if prev:  # keep previously assigned ids on their side so tuning on dev stays honest as labels grow
        pd, pt = set(prev["dev"]), set(prev["test"])
        new["dev"] = sorted(set(new["dev"]) - pt | pd)
        new["test"] = sorted(set(new["test"]) - pd | pt)
    OUT.write_text(json.dumps(new, indent=1) + "\n")
    print(len(new["dev"]), "dev", len(new["test"]), "test", new["strata"])
