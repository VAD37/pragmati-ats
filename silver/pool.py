#!/usr/bin/env python3
"""Build the silver CV pool (<=250). Run: python -I silver/pool.py --out <pool.jsonl>
Reads public/vn CVs + fixture anchors from local-only dirs, masks, stratifies (seed 20261214)."""
import argparse, json, os, random, re, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import mask, pii_hits  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = 20261214
MAXCHARS = 12000
FAMILIES = ["backend", "frontend", "fullstack", "mobile", "data", "devops", "qa", "non_swe"]
FAM_RULES = [  # (family, regex) weighted count on role_hint*3 + text head
    ("mobile", r"\b(android|ios|swift|kotlin|flutter|react native|mobile)\b"),
    ("devops", r"\b(devops|sre|kubernetes|k8s|terraform|ansible|ci/cd|infrastructure|sysadmin|cloud engineer)\b"),
    ("qa", r"\b(qa|quality assurance|tester|test engineer|sdet|automation test|selenium|manual test)\b"),
    ("data", r"\b(data (scientist|engineer|analyst)|machine learning|ml engineer|etl|spark|bi developer|nlp|deep learning|analytics)\b"),
    ("frontend", r"\b(front[- ]?end|react|angular|vue|css|html|ui developer)\b"),
    ("backend", r"\b(back[- ]?end|java|golang|go developer|python|\.net|c#|node\.?js|php|ruby|django|spring|server[- ]side)\b"),
    ("non_swe", r"\b(sales|marketing|accountant|recruiter|hr |designer|product manager|project manager|business analyst|support|content|teller|compliance|risk|operations)\b"),
]
FULLSTACK = re.compile(r"full[- ]?stack", re.I)
LANGS = {
    "java": r"\b(java|spring|kotlin)\b(?!script)", "go": r"\b(golang|go developer|go engineer|\bgo\b)\b",
    "python": r"\b(python|django|flask|fastapi)\b", "dotnet": r"(\.net|c#|asp\.net)",
    "node": r"\b(node\.?js|express|nestjs)\b",
}
SENIOR_WORDS = re.compile(r"\b(senior|sr\.?|lead|principal|staff|architect|head of|manager|director)\b", re.I)
JUNIOR_WORDS = re.compile(r"\b(junior|jr\.?|intern|fresher|trainee|graduate|entry[- ]level)\b", re.I)
VI_CHARS = re.compile(r"[àáảãạâầấẩẫậăằắẳẵặèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.I)

PUB_TARGET = {"backend": 75, "frontend+fullstack": 45, "mobile": 23, "data": 20, "devops+qa": 16, "non_swe": 12}
SUBQUOTA = {"backend": {"java": 25, "go": 15, "dotnet": 15, "python": 10, "node": 10},
            "mobile": {"android": 15, "ios": 8}}
NEAREST = {  # fill-order fallbacks per group
    "backend": ["frontend+fullstack", "data", "devops+qa", "mobile", "non_swe"],
    "frontend+fullstack": ["backend", "mobile", "data", "devops+qa", "non_swe"],
    "mobile": ["frontend+fullstack", "backend", "data", "devops+qa", "non_swe"],
    "data": ["backend", "devops+qa", "frontend+fullstack", "mobile", "non_swe"],
    "devops+qa": ["backend", "data", "frontend+fullstack", "mobile", "non_swe"],
    "non_swe": ["data", "devops+qa", "backend", "frontend+fullstack", "mobile"],
}
SENIOR_SPLIT = [("senior", 0.40), ("mid", 0.35), ("junior", 0.25)]


def group_of(fam):
    return {"frontend": "frontend+fullstack", "fullstack": "frontend+fullstack",
            "devops": "devops+qa", "qa": "devops+qa"}.get(fam, fam)


def years_est(text, hint):
    ys = [int(m) for m in re.findall(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?|năm)", text[:6000], re.I) if int(m) <= 40]
    if ys:
        return float(max(ys))
    try:
        if hint not in (None, ""):
            return float(re.findall(r"\d+(?:\.\d+)?", str(hint))[0])
    except (IndexError, ValueError):
        pass
    yrs = [int(y) for y in re.findall(r"\b(19[89]\d|20[0-3]\d)\b", text)]
    yrs = [y for y in yrs if y <= 2026]
    return float(min(max(yrs) - min(yrs), 25)) if len(yrs) >= 2 else 0.0


def classify(text, role_hint):
    rh = (role_hint or "").lower()
    blob = (rh + " ") * 3 + text[:3000].lower()
    if FULLSTACK.search(blob) and not re.search(r"\b(mobile)\b", rh):
        fam = "fullstack"
    else:
        scores = {f: len(re.findall(rx, blob, re.I)) for f, rx in FAM_RULES}
        fam, best = max(scores.items(), key=lambda kv: kv[1])
        if best == 0:
            fam = "non_swe"
    lang = None
    if fam == "mobile":
        an = len(re.findall(r"\b(android|kotlin)\b", blob, re.I))
        io = len(re.findall(r"\b(ios|swift|flutter|react native|objective-c)\b", blob, re.I))
        lang = "android" if an >= io else "ios"
    if fam == "backend":
        ls = {k: len(re.findall(rx, blob, re.I)) for k, rx in LANGS.items()}
        k, v = max(ls.items(), key=lambda kv: kv[1])
        lang = k if v else "other"
    return fam, lang


def seniority(text, role_hint, years):
    if JUNIOR_WORDS.search(role_hint or ""):
        return "junior"
    if SENIOR_WORDS.search(role_hint or "") or years > 5:
        return "senior"
    return "junior" if years < 2 else "mid"


def doc_lang(text):
    n = max(1, len(re.findall(r"[A-Za-zÀ-ỹ]", text)))
    r = len(VI_CHARS.findall(text)) / n
    return "vi" if r > 0.06 else ("mixed" if r > 0.015 else "en")


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def fixture_anchors(n=10):
    import fitz  # PyMuPDF
    man = json.load(open(os.path.join(ROOT, "fixtures/cvs/manifest.json")))["files"]
    pdfs = [f for f in man if f.get("format") == "pdf" and f.get("role")]
    order = ["backend", "frontend", "data", "devops", "qa", "architect", "ops", "risk", "teller", "compliance"]
    out = []
    for role in order:
        c = sorted([f for f in pdfs if f["role"] == role], key=lambda f: f["id"])
        if not c:
            continue
        f = c[0]
        doc = fitz.open(os.path.join(ROOT, "fixtures/cvs", f["file"]))
        text = "\n".join(p.get_text() for p in doc)
        out.append({"id": "fx-" + f["id"], "source": "fixture", "role_hint": f.get("role_title") or role,
                    "years_hint": None, "text": text, "lang_hint": {"en": "en", "vi": "vi"}.get(f.get("language"), "mixed")})
    return out[:n]


def prep(rec, source):
    text = mask(rec["text"] or "")
    trunc = len(text) > MAXCHARS
    text = text[:MAXCHARS]
    yrs = years_est(text, rec.get("years_hint"))
    fam, lang = classify(text, rec.get("role_hint"))
    return {"id": rec["id"], "source": source, "role_family": fam, "backend_lang": lang,
            "seniority": seniority(text, rec.get("role_hint"), yrs), "years": yrs,
            "lang": rec.get("lang") or rec.get("lang_hint") or doc_lang(text),
            "role_hint": rec.get("role_hint"), "truncated": trunc, "chars": len(text), "text": text}


def split_targets(total, weights):
    s = sum(weights.values())
    raw = {k: v * total / s for k, v in weights.items()}
    out = {k: int(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[: total - sum(out.values())]:
        out[k] += 1
    return out


def stratify(public, n_pub, rng):
    """public: list of prepped dicts. Returns chosen list."""
    by = defaultdict(list)
    for r in public:
        by[group_of(r["role_family"])].append(r)
    for g in by:
        rng.shuffle(by[g])
    tg = split_targets(n_pub, PUB_TARGET)
    chosen, used = [], set()

    def pick_sen(cands, k):
        got = []
        for sen, w in split_targets(k, dict(SENIOR_SPLIT)).items():
            for r in [r for r in cands if r["seniority"] == sen and r["id"] not in used][:w]:
                got.append(r); used.add(r["id"])
        for r in cands:  # top up from any seniority
            if len(got) >= k:
                break
            if r["id"] not in used:
                got.append(r); used.add(r["id"])
        return got

    def take(g, k):
        cands = [r for r in by[g] if r["id"] not in used]
        sq = SUBQUOTA.get(g)
        if not sq:
            return pick_sen(cands, k)
        got = []
        for sub, kk in split_targets(k, sq).items():
            got += pick_sen([r for r in cands if r["backend_lang"] == sub], kk)
        if len(got) < k:  # fill from any sub of the same group
            got += pick_sen([r for r in cands if r["id"] not in used], k - len(got))
        return got

    short = 0
    for g, k in tg.items():
        got = take(g, k)
        chosen += got
        if len(got) < k:
            print(f"NOTE shortfall {g}: wanted {k}, got {len(got)}")
            short += k - len(got)
    # fill shortfall from nearest families
    for g in tg:
        for near in NEAREST[g]:
            if short <= 0:
                break
            got = take(near, short)
            chosen += got; short -= len(got)
    return chosen


def main():
    ap = argparse.ArgumentParser()
    d = os.path.join(ROOT, ".agents/local/silver")
    ap.add_argument("--out", default=os.path.join(d, "pool.jsonl"))
    ap.add_argument("--public", default=os.path.join(d, "public_cvs.jsonl"))
    ap.add_argument("--vn", default=os.path.join(d, "vn_cvs.jsonl"))
    ap.add_argument("--max", type=int, default=250)
    ap.add_argument("--vn-target", type=int, default=50)
    ap.add_argument("--no-fixtures", action="store_true")
    a = ap.parse_args()
    rng = random.Random(SEED)

    fx = [] if a.no_fixtures else [prep(r, "fixture") for r in fixture_anchors(10)]
    vn_all = [prep(r, "vn") for r in read_jsonl(a.vn)]
    lo, hi = round(a.max * 0.10), round(a.max * 0.25)  # 25..62 (10-25%)
    n_vn = max(lo, min(hi, a.vn_target))
    if len(vn_all) < lo:
        print(f"WARNING: only {len(vn_all)} Vietnamese CVs (< {lo}); taking all")
    rng.shuffle(vn_all)
    vn = vn_all[:n_vn]
    pub_all = [prep(r, "public:" + str(r.get("source", ""))) for r in read_jsonl(a.public)]
    n_pub = max(0, a.max - len(vn) - len(fx))
    pub = stratify(pub_all, n_pub, rng)
    pool = fx + vn + pub
    bad = [r["id"] for r in pool if pii_hits(r["text"])]
    if bad:
        print(f"WARNING: {len(bad)} CVs still hit the PII scan after masking, dropped: {bad[:10]}")
        pool = [r for r in pool if r["id"] not in bad]
    if len({r["id"] for r in pool}) != len(pool):
        sys.exit("duplicate ids in pool")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        for r in pool:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"pool: {len(pool)} CVs -> {a.out}")
    print("by source:", dict(Counter(r["source"].split(":")[0] for r in pool)))
    print("by family:", dict(Counter(r["role_family"] for r in pool)))
    print("by seniority:", dict(Counter(r["seniority"] for r in pool)))
    print("backend langs:", dict(Counter(r["backend_lang"] for r in pool if r["role_family"] == "backend")))
    print("mobile subs:", dict(Counter(r["backend_lang"] for r in pool if r["role_family"] == "mobile")))
    print("truncated:", sum(r["truncated"] for r in pool))
    if len(pool) > a.max:
        sys.exit("pool exceeds max")


if __name__ == "__main__":
    main()
