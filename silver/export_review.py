"""Build a human review folder from the silver labels (LOCAL ONLY: it contains masked CV text).

Usage: $PY -I silver/export_review.py  -> .agents/local/silver/review/
  README.md            how to verify, counts, links
  ranked/jd-XX.md      all CVs ranked by score for that JD: rank, cv, score, bucket, must-haves, reasoning
  overall.md           every CV with its best JD and score, sorted
  cvs/<cv_id>.md       the masked CV text the model saw, plus its 10 scores
  all_pairs.csv        one row per CV x JD (open in a spreadsheet to sort and filter)
  spot_check.md        30 random pairs (seeded) with a blank verdict column for the owner
"""
import importlib, csv, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
score = importlib.import_module("score")

D = score.D
OUT = os.path.join(D, "review")


def front(spec_path):
    t = open(spec_path, encoding="utf-8").read()
    m = re.search(r"^title:\s*(.+)$", t, re.M); c = re.search(r"^company:\s*(.+)$", t, re.M)
    return (m.group(1).strip().strip("\"'") if m else ""), (c.group(1).strip().strip("\"'") if c else "")


def mh_text(jd_musts, s):
    if not s["must_haves"]:
        return "n/a (wrong placement)"
    sym = {"met": "✔", "partial": "~", "missing": "✘"}
    return "; ".join(f"{sym.get(x['verdict'], '?')} {jd_musts[x['m'] - 1] if 0 < x['m'] <= len(jd_musts) else x['m']}"
                     + (f" «{x['evidence']}»" if x["evidence"] else "") for x in s["must_haves"])


def cell(t):
    return str(t).replace("|", "\\|").replace("\n", " ")


def main():
    labels = score.read_jsonl(os.path.join(D, "labels.jsonl"))
    pool = {r["id"]: r for r in score.read_jsonl(os.path.join(D, "pool.jsonl"))}
    spec_dir = os.path.join(score.HERE, "jds")
    jd_ids = sorted(f[:-3] for f in os.listdir(spec_dir) if re.fullmatch(r"jd-\d+\.md", f))
    musts = {j: score.spec_must_haves(open(os.path.join(spec_dir, j + ".md"), encoding="utf-8").read()) for j in jd_ids}
    names = {j: front(os.path.join(spec_dir, j + ".md")) for j in jd_ids}
    for sub in ("ranked", "cvs"):
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)

    rows = []
    for l in labels:
        p = pool.get(l["cv_id"], {})
        for s in l["scores"]:
            rows.append({"cv_id": l["cv_id"], "source": p.get("source", "").split(":")[0], "family": p.get("role_family", ""),
                         "seniority": p.get("seniority", ""), "years": p.get("years", ""), "jd_id": s["jd_id"],
                         "score": s["score"], "bucket": s["bucket"], "reasoning": s["reasoning"],
                         "must_haves": mh_text(musts[s["jd_id"]], s)})

    with open(os.path.join(OUT, "all_pairs.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    for j in jd_ids:
        rs = sorted((r for r in rows if r["jd_id"] == j), key=lambda r: -r["score"])
        t, c = names[j]
        lines = [f"# {j}: {t} ({c})", "", "Must-haves: " + "; ".join(f"{i}. {m}" for i, m in enumerate(musts[j], 1)), "",
                 "✔ met · ~ partial · ✘ missing · «quote from the CV»", "",
                 "| # | CV | source | family / seniority | score | bucket | must-haves | reasoning |", "|---|---|---|---|---|---|---|---|"]
        for i, r in enumerate(rs, 1):
            lines.append(f"| {i} | [{r['cv_id']}](../cvs/{r['cv_id']}.md) | {r['source']} | {r['family']} / {r['seniority']} | "
                         f"{r['score']} | {r['bucket']} | {cell(r['must_haves'])} | {cell(r['reasoning'])} |")
        open(os.path.join(OUT, "ranked", j + ".md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

    best = []
    for l in labels:
        top = max(l["scores"], key=lambda s: s["score"])
        best.append((top["score"], l["cv_id"], top["jd_id"], top["bucket"]))
        p = pool.get(l["cv_id"], {})
        body = [f"# {l['cv_id']}", "", f"source {p.get('source', '').split(':')[0]} · family {p.get('role_family', '')} · seniority {p.get('seniority', '')} · "
                f"years {p.get('years', '')} · lang {p.get('lang', '')}", "", "| JD | score | bucket | reasoning |", "|---|---|---|---|"]
        for s in sorted(l["scores"], key=lambda s: -s["score"]):
            body.append(f"| [{s['jd_id']}](../ranked/{s['jd_id']}.md) {cell(names[s['jd_id']][0])} | {s['score']} | {s['bucket']} | {cell(s['reasoning'])} |")
        body += ["", "## CV text the model saw (masked)", "", "```text", p.get("text", "(not in pool)"), "```"]
        open(os.path.join(OUT, "cvs", l["cv_id"] + ".md"), "w", encoding="utf-8").write("\n".join(body) + "\n")
    best.sort(reverse=True)
    ov = ["# All CVs by their best score", "", "| # | CV | best JD | score | bucket |", "|---|---|---|---|---|"]
    ov += [f"| {i} | [{c}](cvs/{c}.md) | [{j}](ranked/{j}.md) | {s} | {b} |" for i, (s, c, j, b) in enumerate(best, 1)]
    open(os.path.join(OUT, "overall.md"), "w", encoding="utf-8").write("\n".join(ov) + "\n")

    pick = random.Random(20261214).sample(rows, min(30, len(rows)))
    sc = ["# Spot check: 30 random pairs", "", "Open the CV, read the JD must-haves, write agree / disagree and the score you would give.", "",
          "| # | CV | JD | score | bucket | reasoning | your verdict | your score |", "|---|---|---|---|---|---|---|---|"]
    sc += [f"| {i} | [{r['cv_id']}](cvs/{r['cv_id']}.md) | [{r['jd_id']}](ranked/{r['jd_id']}.md) | {r['score']} | {r['bucket']} | {cell(r['reasoning'])} | | |"
           for i, r in enumerate(pick, 1)]
    open(os.path.join(OUT, "spot_check.md"), "w", encoding="utf-8").write("\n".join(sc) + "\n")

    n = {}
    for r in rows:
        n[r["bucket"]] = n.get(r["bucket"], 0) + 1
    readme = ["# Silver set: review folder (local only, never commit)", "",
              f"{len(labels)} CVs × {len(jd_ids)} JDs = {len(rows)} labelled pairs. Buckets: " + ", ".join(f"{k} {v}" for k, v in sorted(n.items())) + ".", "",
              "How to verify in about 20 minutes:",
              "1. Open `spot_check.md` and judge the 30 random pairs (agree or disagree, your score).",
              "2. Open one `ranked/jd-XX.md` you know well. Is the top 10 right? Is anyone obviously misplaced?",
              "3. Sort `all_pairs.csv` by score in a spreadsheet to scan the whole set.", "",
              "Files: `ranked/` (per JD, best first), `overall.md` (each CV's best match), `cvs/` (masked CV text + its 10 scores), `all_pairs.csv`.",
              "Method and numbers: `silver/report.md` and `silver/README.md` in the repo. JD summaries: `silver/jds/`. Full JD texts: `../jds/`.",
              "", "| JD | title | company |", "|---|---|---|"]
    readme += [f"| [{j}](ranked/{j}.md) | {cell(names[j][0])} | {cell(names[j][1])} |" for j in jd_ids]
    open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write("\n".join(readme) + "\n")
    print(f"review folder: {OUT} ({len(labels)} CVs, {len(rows)} pairs)")


if __name__ == "__main__":
    main()
