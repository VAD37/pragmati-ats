"""Fallback when the API is unavailable: score the pool with Fable subagents.

prepare: write the exact system prompt and batch files of unscored CVs (plus a retest set) to .agents/local/silver/batches/.
merge:   validate each batch output with score.validate and append to labels.jsonl or labels_retest.jsonl.
Run with the tools venv: $PY -I silver/batch.py prepare --size 15 --retest 24 ; $PY -I silver/batch.py merge
"""
import importlib, jsonschema, argparse, glob, hashlib, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
score = importlib.import_module("score")

B = os.path.join(score.D, "batches")


def prepare(size, retest):
    ids, jds_text, nm = score.load_jds(os.path.join(score.D, "jds"), os.path.join(score.HERE, "jds"))
    sys_text = score.system_text(jds_text)
    os.makedirs(B, exist_ok=True)
    open(os.path.join(B, "system_prompt.txt"), "w", encoding="utf-8").write(sys_text)
    json.dump({"jd_ids": ids, "must_have_counts": nm, "prompt_sha": hashlib.sha256(sys_text.encode()).hexdigest()[:12]},
              open(os.path.join(B, "meta.json"), "w"))
    pool = score.read_jsonl(os.path.join(score.D, "pool.jsonl"))
    done = [l["cv_id"] for l in score.read_jsonl(os.path.join(score.D, "labels.jsonl"))]
    todo = [r for r in pool if r["id"] not in set(done)]
    by_id = {r["id"]: r for r in pool}
    n = 0
    for i in range(0, len(todo), size):
        n += 1
        with open(os.path.join(B, f"b{n:02d}.jsonl"), "w", encoding="utf-8") as f:
            for r in todo[i:i + size]:
                f.write(json.dumps({"id": r["id"], "text": r["text"]}, ensure_ascii=False) + "\n")
    pick = random.Random(20261214).sample(sorted(done), min(retest, len(done)))
    half = (len(pick) + 1) // 2
    for k, chunk in enumerate([pick[:half], pick[half:]], 1):
        with open(os.path.join(B, f"r{k:02d}.jsonl"), "w", encoding="utf-8") as f:
            for cid in chunk:
                f.write(json.dumps({"id": cid, "text": by_id[cid]["text"]}, ensure_ascii=False) + "\n")
    print(f"{len(todo)} unscored CVs in {n} batches of <= {size}; retest {len(pick)} in r01, r02; system prompt {len(sys_text)} chars")


def merge():
    meta = json.load(open(os.path.join(B, "meta.json")))
    ids, nm = meta["jd_ids"], meta["must_have_counts"]
    ok = bad = 0
    for path in sorted(glob.glob(os.path.join(B, "*.out.jsonl"))):
        retest = os.path.basename(path).startswith("r")
        dest = os.path.join(score.D, "labels_retest.jsonl" if retest else "labels.jsonl")
        have = {l["cv_id"] for l in score.read_jsonl(dest)}
        want = {json.loads(l)["id"] for l in open(path.replace(".out.jsonl", ".jsonl"), encoding="utf-8") if l.strip()}
        for line in open(path, encoding="utf-8"):
            if not line.strip():
                continue
            try:
                lab = json.loads(line)
                if lab.get("cv_id") not in want:
                    raise ValueError(f"unexpected cv_id {lab.get('cv_id')}")
                score.validate(lab, ids, nm)
            except (ValueError, KeyError, TypeError, jsonschema.ValidationError) as e:
                bad += 1
                print(f"REJECT {os.path.basename(path)}: {str(e)[:120]}")
                continue
            if lab["cv_id"] in have:
                continue
            lab.update(model="claude-fable-5-2", effort="subagent", prompt_sha=meta["prompt_sha"])
            with open(dest, "a", encoding="utf-8") as f:
                f.write(json.dumps(lab, ensure_ascii=False) + "\n")
            have.add(lab["cv_id"]); ok += 1
    print(f"merged {ok}, rejected {bad}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prepare", "merge"])
    ap.add_argument("--size", type=int, default=15)
    ap.add_argument("--retest", type=int, default=24)
    a = ap.parse_args()
    prepare(a.size, a.retest) if a.cmd == "prepare" else merge()
