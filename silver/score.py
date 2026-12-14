#!/usr/bin/env python3
"""Fable scoring of the silver CV pool against 10 JDs. See silver/README.md.
Run with the tools venv: .agents/local/silver/tools/.venv/bin/python -I silver/score.py [flags]"""
import argparse, hashlib, json, os, random, re, sys, threading, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import pii_hits  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import ai_ledger as ledger  # noqa: E402

ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, ".agents/local/silver")
DEFAULT_MODEL = "claude-fable-5-2"
# USD per 1M tokens: input, output, cache read, cache write (5 min = 1.25x input)
PRICES = {"claude-fable-5-2": (8.0, 40.0, 0.20, 10.0), "claude-fable-5-1": (10.0, 50.0, 0.25, 12.5),
          "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0), "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5)}
EST_OUT_TOKENS = 3000  # JSON (~2.5k) + thinking; dry-run assumption
BUCKETS = ["best_fit", "good", "bad_fit", "junior", "wrong_placement"]
FAMS = ["backend", "frontend", "fullstack", "mobile", "data", "devops", "qa", "non_swe"]
BAND = {"best_fit": (80, 100), "good": (55, 79), "bad_fit": (30, 54), "junior": (30, 69), "wrong_placement": (0, 29)}
QUOTA = {"best_fit": 50, "bad_fit": 50, "junior": 50, "wrong_placement": 20}
PER_JD_BEST = 5


def schema(jd_ids):
    return {
        "type": "object", "required": ["cv_id", "profile", "scores"], "additionalProperties": False,
        "properties": {
            "cv_id": {"type": "string"}, "model": {"type": "string"}, "effort": {"type": "string"},
            "prompt_sha": {"type": "string"},
            "profile": {"type": "object", "required": ["role_family", "seniority", "years", "lang"],
                        "properties": {"role_family": {"enum": FAMS}, "seniority": {"enum": ["junior", "mid", "senior"]},
                                       "years": {"type": "number", "minimum": 0, "maximum": 60},
                                       "lang": {"enum": ["vi", "en", "mixed"]}}},
            "scores": {"type": "array", "minItems": len(jd_ids), "maxItems": len(jd_ids), "items": {
                "type": "object", "required": ["jd_id", "score", "bucket", "must_haves", "reasoning"],
                "properties": {"jd_id": {"enum": list(jd_ids)}, "score": {"type": "integer", "minimum": 0, "maximum": 100},
                               "bucket": {"enum": BUCKETS},
                               "must_haves": {"type": "array", "maxItems": 6, "items": {
                                   "type": "object", "required": ["m", "verdict", "evidence"], "additionalProperties": False,
                                   "properties": {"m": {"type": "integer", "minimum": 1, "maximum": 6},
                                                  "verdict": {"enum": ["met", "partial", "missing"]},
                                                  "evidence": {"type": "string", "maxLength": 300}}}},
                               "reasoning": {"type": "string", "maxLength": 400}}}},
        },
    }


def validate(label, jd_ids, jd_nm=None):
    import jsonschema
    jsonschema.validate(label, schema(jd_ids))
    got = [s["jd_id"] for s in label["scores"]]
    if sorted(got) != sorted(jd_ids):
        raise ValueError(f"jd_ids mismatch: {got}")
    for s in label["scores"]:
        if len(s["reasoning"].split()) > 30:
            raise ValueError(f"reasoning > 30 words in {s['jd_id']}")
        ms = [x["m"] for x in s["must_haves"]]
        if len(set(ms)) != len(ms):
            raise ValueError(f"duplicate m in {s['jd_id']}")
        if jd_nm and any(m > jd_nm.get(s["jd_id"], 6) for m in ms):
            raise ValueError(f"m out of range in {s['jd_id']}")
        if s["bucket"] == "wrong_placement" and ms:
            raise ValueError(f"wrong_placement must have empty must_haves in {s['jd_id']}")
        lo, hi = BAND[s["bucket"]]
        if not lo <= s["score"] <= hi:
            raise ValueError(f"score {s['score']} outside {s['bucket']} band in {s['jd_id']}")
        if s["bucket"] == "best_fit" and any(x["verdict"] != "met" for x in s["must_haves"]):
            raise ValueError(f"best_fit needs every must-have met in {s['jd_id']}")
        for x in s["must_haves"]:
            if x["verdict"] == "missing" and x["evidence"]:
                x["evidence"] = ""  # normalise: a missing item carries no evidence
            if len(x["evidence"].split()) > 15:
                x["evidence"] = " ".join(x["evidence"].split()[:15])  # normalise: trim, do not fail the CV


def read_jsonl(p):
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for l in f:
            if l.strip():
                try:
                    out.append(json.loads(l))
                except json.JSONDecodeError:
                    pass
    return out


def spec_must_haves(spec):
    """Mini front-matter parse (no yaml dep): inline [a, b] or '- item' block list."""
    m = re.search(r"^must_haves:\s*(.*?)(?=^\w[\w_]*:|\Z|^---)", spec, re.S | re.M)
    if not m:
        return []
    body = m.group(1).rstrip()
    if body.lstrip().startswith("["):
        items = [x.strip().strip("\"'") for x in body.strip().strip("[]").split(",")]
    else:
        items = [re.sub(r"^\s*-\s*", "", l).strip().strip("\"'") for l in body.splitlines() if l.strip().startswith("-")]
    return [i for i in items if i][:6]


def load_jds(full_dir, spec_dir):
    files = sorted(f for f in os.listdir(full_dir) if re.fullmatch(r"jd-\d+\.md", f))
    if not files:
        sys.exit(f"no jd-NN.md in {full_dir}")
    parts, ids, nm = [], [], {}
    for f in files:
        jid = f[:-3]
        ids.append(jid)
        body = open(os.path.join(full_dir, f), encoding="utf-8").read().strip()
        sp = os.path.join(spec_dir, f)
        spec = open(sp, encoding="utf-8").read().strip() if os.path.exists(sp) else ""
        mh = spec_must_haves(spec)
        nm[jid] = len(mh) or 6
        numbered = "".join(f"{i}. {x}\n" for i, x in enumerate(mh, 1))
        parts.append(f"=== JD {jid} ===\n{body}\n" + (f"--- structured spec for {jid} ---\n{spec}\n" if spec else "")
                     + (f"--- must-haves of {jid}, report by number m ---\n{numbered}" if mh else ""))
    return ids, "\n".join(parts), nm


def system_text(jds_text):
    rubric = open(os.path.join(HERE, "prompt.md"), encoding="utf-8").read()
    return rubric + "\n\n# JOB DESCRIPTIONS\n\n" + jds_text


def get_key():
    k = os.environ.get("ANTHROPIC_API_KEY")
    if k:
        return k
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            m = re.match(r"\s*(?:export\s+)?ANTHROPIC_API_KEY\s*=\s*(.*)$", line)
            if m:
                return m.group(1).strip().strip('"').strip("'")
    sys.exit("ANTHROPIC_API_KEY not found in env or .env")


def usd(model, u_in, u_cw, u_cr, u_out):
    pi, po, pcr, pcw = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return (u_in * pi + u_cw * pcw + u_cr * pcr + u_out * po) / 1e6


def parse_json(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    if not t.startswith("{"):
        i, j = t.find("{"), t.rfind("}")
        t = t[i:j + 1] if i >= 0 and j > i else t
    return json.loads(t)


class Scorer:
    def __init__(self, a, jd_ids, jd_nm, sys_text):
        import anthropic
        self.a, self.jd_ids, self.jd_nm, self.sys_text = a, jd_ids, jd_nm, sys_text
        self.sha = hashlib.sha256(sys_text.encode()).hexdigest()[:12]
        self.client = anthropic.Anthropic(api_key=get_key(), max_retries=3, timeout=900)
        self.lock = threading.Lock()
        self.sys_blocks = [{"type": "text", "text": sys_text, "cache_control": {"type": "ephemeral"}}]

    def call(self, messages):
        t0 = time.time()
        # reserve before the request; the estimate counts the output we expect (EST_OUT_TOKENS), not the 16000 ceiling
        res = ledger.reserve(ledger.estimate_usd(self.a.model, len(self.sys_text) // 4 + len(str(messages)), EST_OUT_TOKENS + 1000),
                             "silver-label", self.a.model, "fable labelling")
        try:
            r = self.client.messages.create(model=self.a.model, max_tokens=16000, system=self.sys_blocks,
                                            messages=messages, output_config={"effort": self.a.effort})
        except BaseException:
            res.release()
            raise
        u = r.usage
        res.commit(u.input_tokens, u.output_tokens, usd(self.a.model, u.input_tokens, getattr(u, "cache_creation_input_tokens", 0) or 0,
                                                        getattr(u, "cache_read_input_tokens", 0) or 0, u.output_tokens))
        return r, time.time() - t0

    def score_one(self, rec):
        cid = rec["id"]
        user = f"cv_id: {cid}\n\n<cv>\n{rec['text']}\n</cv>"
        messages = [{"role": "user", "content": user}]
        tot = Counter(); lat = 0.0; label = None; err = None
        for attempt in range(2):
            try:
                r, dt = self.call(messages)
            except Exception as e:  # retries exhausted: still return a cost row
                err = f"{type(e).__name__}: {str(e)[:200]}"
                break
            lat += dt
            u = r.usage
            tot["in"] += u.input_tokens; tot["out"] += u.output_tokens
            tot["cw"] += getattr(u, "cache_creation_input_tokens", 0) or 0
            tot["cr"] += getattr(u, "cache_read_input_tokens", 0) or 0
            if r.stop_reason == "refusal":
                err = "refusal"; break
            text = next((b.text for b in r.content if b.type == "text"), "")
            try:
                label = parse_json(text)
                label["cv_id"] = cid
                label.update(model=self.a.model, effort=self.a.effort, prompt_sha=self.sha)
                validate(label, self.jd_ids, self.jd_nm)
                err = None
                break
            except Exception as e:  # invalid JSON or schema -> one retry
                err = f"{type(e).__name__}: {str(e)[:300]}"
                label = None
                messages = [{"role": "user", "content": user},
                            {"role": "assistant", "content": text or "{}"},
                            {"role": "user", "content": f"Invalid output ({err}). Reply with the corrected JSON object only."}]
        cost = {"cv_id": cid, "input_tokens": tot["in"], "cache_creation_input_tokens": tot["cw"],
                "cache_read_input_tokens": tot["cr"], "output_tokens": tot["out"],
                "usd": round(usd(self.a.model, tot["in"], tot["cw"], tot["cr"], tot["out"]), 5),
                "latency_s": round(lat, 1), "model": self.a.model}
        return label, cost, err


def append(path, obj, lock):
    with lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def est_tokens(s):
    return len(s) // 4


def dry_run(pool, sys_text, model):
    pi, po, pcr, pcw = PRICES.get(model, PRICES[DEFAULT_MODEL])
    sysq = est_tokens(sys_text)
    cvq = sum(est_tokens(r["text"]) + 30 for r in pool)
    n = len(pool)
    total = (sysq * pcw + max(0, n - 1) * sysq * pcr + cvq * pi + n * EST_OUT_TOKENS * po) / 1e6
    print(f"DRY RUN model={model} cvs={n}")
    print(f"  system prompt ~{sysq} tok (cached); CV text ~{cvq // max(n, 1)} tok avg; output assumed {EST_OUT_TOKENS} tok/CV")
    print(f"  prices $/M: in {pi} out {po} cache-read {pcr} cache-write {pcw}")
    print(f"  ESTIMATED TOTAL ~${total:.2f}  (~${total / max(n, 1):.3f}/CV); ledger ${ledger.total_usd():.2f} of ${ledger.cap_usd():.2f} cap")
    return total


def check(a, jd_ids, jd_nm):
    labels = read_jsonl(a.labels)
    bad, ok = 0, []
    for l in labels:
        try:
            validate(l, jd_ids, jd_nm); ok.append(l)
        except Exception as e:
            bad += 1; print(f"INVALID {l.get('cv_id')}: {str(e)[:120]}")
    overall = Counter(); per = defaultdict(Counter)
    for l in ok:
        for s in l["scores"]:
            overall[s["bucket"]] += 1; per[s["jd_id"]][s["bucket"]] += 1
    print(f"labels: {len(labels)} total, {len(ok)} valid, {bad} invalid")
    print("overall:", {b: overall[b] for b in BUCKETS})
    for j in jd_ids:
        print(f"  {j}:", {b: per[j][b] for b in BUCKETS})
    fails = [f"{b}={overall[b]} < {q}" for b, q in QUOTA.items() if overall[b] < q]
    fails += [f"{j} best_fit={per[j]['best_fit']} < {PER_JD_BEST}" for j in jd_ids if per[j]["best_fit"] < PER_JD_BEST]
    if bad:
        fails.append(f"{bad} invalid labels")
    if fails:
        print("QUOTA FAIL:", "; ".join(fails)); return 1
    print("QUOTA OK"); return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", default=os.path.join(D, "pool.jsonl"))
    ap.add_argument("--labels", default=os.path.join(D, "labels.jsonl"))
    ap.add_argument("--retest", default=os.path.join(D, "labels_retest.jsonl"))
    ap.add_argument("--cost", default=os.path.join(D, "cost.jsonl"))
    ap.add_argument("--jds-full", default=os.path.join(D, "jds"))
    ap.add_argument("--jds-spec", default=os.path.join(HERE, "jds"))
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--max-usd", type=float, default=60.0)
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--confirm-spend", action="store_true", help="required when the estimate is over $1")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids")
    ap.add_argument("--rescore", type=int)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    jd_ids, jds_text, jd_nm = load_jds(a.jds_full, a.jds_spec)
    if a.check:
        sys.exit(check(a, jd_ids, jd_nm))
    pool = read_jsonl(a.pool)
    if not pool:
        sys.exit(f"empty pool: {a.pool}")
    by_id = {r["id"]: r for r in pool}
    sys_text = system_text(jds_text)
    out_path = a.labels
    if a.rescore:
        done = [l["cv_id"] for l in read_jsonl(a.labels)]
        already = {l["cv_id"] for l in read_jsonl(a.retest)}
        pick = random.Random(20261214).sample(sorted(done), min(a.rescore, len(done)))
        todo = [by_id[i] for i in pick if i in by_id and i not in already]
        out_path = a.retest
    else:
        done = {l["cv_id"] for l in read_jsonl(a.labels)}
        todo = [r for r in pool if r["id"] not in done]
        if a.ids:
            want = set(a.ids.split(","))
            todo = [r for r in todo if r["id"] in want]
    if a.limit:
        todo = todo[: a.limit]
    if a.dry_run:
        dry_run(todo or pool, sys_text, a.model); print(f"  cap --max-usd {a.max_usd}"); return
    if not todo:
        print("nothing to score"); return
    try:
        ledger.require_confirm(dry_run(todo, sys_text, a.model), a.confirm_spend)
    except ledger.NeedsConfirm as e:
        sys.exit(str(e))
    clean = []
    for r in todo:
        h = pii_hits(r["text"])
        if h:
            print(f"REFUSED {r['id']}: PII scan hit {sorted({k for k, _ in h})}"); continue
        clean.append(r)
    sc = Scorer(a, jd_ids, jd_nm, sys_text)
    print(f"max-usd cap: ${a.max_usd:.2f}; prompt_sha {sc.sha}")
    lock = threading.Lock(); spent = 0.0; nok = 0; nfail = 0

    def run(rec):
        if spent >= a.max_usd:
            return rec["id"], None, "skipped: --max-usd cap reached"
        label, cost, err = sc.score_one(rec)
        append(a.cost, cost, lock)
        if label:
            append(out_path, label, lock)
        return rec["id"], cost, err

    def report(res):
        nonlocal spent, nok, nfail
        cid, cost, err = res
        if cost is None:
            nfail += 1; print(f"SKIP {cid}: {err}"); return
        spent += cost["usd"]
        if err:
            nfail += 1; print(f"FAIL {cid}: {err}")
        else:
            nok += 1; print(f"ok {cid} ${cost['usd']:.3f} {cost['latency_s']}s cache_read={cost['cache_read_input_tokens']}")

    if clean:  # first call alone so the prompt cache exists before the parallel burst
        report(run(clean[0]))
        with ThreadPoolExecutor(max_workers=max(1, a.concurrency)) as ex:
            for fut in as_completed([ex.submit(run, r) for r in clean[1:]]):
                try:
                    report(fut.result())
                except Exception as e:
                    nfail += 1; print(f"ERROR {type(e).__name__}: {str(e)[:200]}")
    print(f"done: {nok} ok, {nfail} failed, total ${spent:.3f} -> {out_path}")
    sys.exit(1 if nfail else 0)


if __name__ == "__main__":
    try:
        main()
    except ledger.CapExceeded as e:
        sys.exit(f"STOPPED: {e}")
