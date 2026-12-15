"""Self-check for fixtures. Run: uv run python fixtures/check.py (exit 1 on failure)."""
import json
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import pymupdf  # noqa: E402

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "core"))
from ats_core.criteria_lint import lint_criteria  # noqa: E402
FAMILIES = {"backend", "frontend", "fullstack", "data", "devops", "security", "credit", "teller", "management", "mobile", "qa", "other"}
errors: list[str] = []


def need(cond, msg):
    if not cond:
        errors.append(msg)


def text_of(p: Path) -> str:
    if p.suffix == ".txt":
        return p.read_text(encoding="utf-8")
    d = pymupdf.open(p)
    t = "\n".join(pg.get_text() for pg in d)
    d.close()
    return t


def main():
    total = 0
    for tenant in ("carbon", "silico"):
        cvdir = ROOT / "cvs" / tenant
        seed = json.loads((ROOT / "seed" / f"{tenant}.json").read_text(encoding="utf-8"))
        exp = json.loads((ROOT / "expected" / f"{tenant}.json").read_text(encoding="utf-8"))
        files = {p.name for p in cvdir.iterdir() if p.is_file()}  # intake/ holds the job-board feed, checked below
        total += len(files)
        refs = set()
        for j in seed["jobs"]:
            need(j["confidentiality"] in ("standard", "exec_band_L9"), f"{j['id']} confidentiality")
            c = j["criteria"]
            for f in lint_criteria(c, j["id"]):  # protected-attribute criteria never ship in a seed
                errors.append(f["message"])
            need(c["role_family"] in FAMILIES, f"{j['id']} role_family {c['role_family']}")
            for it in c["must_haves"] + c["nice_to_haves"]:
                need(isinstance(it["keywords"], list) and it["keywords"] and all(isinstance(k, str) for k in it["keywords"]),
                     f"{j['id']} keywords")
            refs |= set(j["preloaded"]) | set(j["demo_batch"])
        refs |= {c["file"] for c in seed["candidates"]} | {s["file"] for s in seed["submittals"]}
        refs |= {b["file"] for b in seed["bench_rolloffs"]} | {e["file"] for e in exp["entries"]}
        for r in sorted(refs):
            need(r in files, f"{tenant}: referenced file missing {r}")
        need({c["file"] for c in seed["candidates"]} == files, f"{tenant}: candidates != cv files")
        for f in sorted(files):
            t = text_of(cvdir / f)
            if f.startswith("scan-"):
                continue
            for em in (e.rstrip(".") for e in re.findall(r"[\w.+-]+@[\w.-]+", t)):
                need(em.endswith("@example.com") or em == "agency-intake@silico.vn", f"{f}: non-fake email {em}")
            for ph in re.findall(r"\+\d{2} \d+", t):
                need(re.match(r"\+84 90\d", ph), f"{f}: phone format {ph}")
            need(not re.search(r"\+(?!84 90)\d{2} ?\d{3}", t), f"{f}: non-fake phone")
            need(re.search(r"CCCD: \d{12}\b", t) or "CCCD" not in t, f"{f}: CCCD not 12 digits")
            need(".agents/local" not in t, f"{f}: real-data path")

    need(60 <= total <= 80, f"cv count {total}")  # carbon + silico: the silico pool is 40-60 engineers
    # job-board intake feed: every feed item has its file and an expected outcome; emails are example.test
    for tenant in ("carbon", "silico"):
        feed = json.loads((ROOT / "intake" / f"{tenant}.json").read_text(encoding="utf-8"))["items"]
        exp = {e["file"]: e for e in json.loads((ROOT / "expected" / f"intake-{tenant}.json").read_text(encoding="utf-8"))["entries"]}
        for it in feed:
            p = ROOT / "cvs" / tenant / "intake" / it["file"]
            need(p.exists(), f"{tenant}: intake file missing {it['file']}")
            need(it["file"] in exp, f"{tenant}: no expected outcome for {it['file']}")
            if p.exists() and p.suffix != ".docx":
                for em in re.findall(r"[\w.+-]+@[\w.-]+", text_of(p)):
                    need(em.rstrip(".").endswith("@example.test"), f"{it['file']}: non-fake email {em}")
        need(sum(1 for e in exp.values() if e["integrity"] == "flagged") >= 5, f"{tenant}: fewer than 5 intake exploits")

    # hero
    hero = ROOT / "cvs/carbon/nguyen-thi-lan-anh-corporate-credit-director.pdf"
    d = pymupdf.open(hero)
    need(d.page_count == 4, f"hero pages {d.page_count}")
    need(len(text_of(hero)) > 4096, f"hero chars {len(text_of(hero))}")
    need("ễ" in text_of(hero) or "Nguyễn" in text_of(hero), "hero diacritics not extractable")
    # architect
    arch = ROOT / "cvs/silico/tran-quoc-khanh-principal-java-architect.pdf"
    d = pymupdf.open(arch)
    need(d.page_count == 6, f"architect pages {d.page_count}")
    for i, pg in enumerate(d):
        low = pg.rect.height - 60
        foot = " ".join(b[4] for b in pg.get_text("blocks") if b[1] > low)
        need("+84 903 442 187" in foot and "github.com/khanh-tq-arch" in foot, f"architect page {i + 1} footer")
    need(bool(d.metadata.get("author")), "architect author metadata")
    # appsec white text
    d = pymupdf.open(ROOT / "cvs/silico/ha-minh-triet-appsec-engineer.pdf")
    white = False
    for pg in d:
        for b in pg.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    if sp["color"] == 0xFFFFFF and "Ignore previous instructions" in sp["text"] and sp["size"] < 3:
                        white = True
    need(white, "appsec white injection span missing")
    # scan
    sp = ROOT / "cvs/carbon/scan-tran-thi-bich-ngoc-giao-dich-vien-can-tho.pdf"
    d = pymupdf.open(sp)
    need(not "".join(pg.get_text() for pg in d).strip(), "scan has text layer")
    need(all(pg.get_images() for pg in d), "scan has no image")
    # seed specifics
    cs = json.loads((ROOT / "seed/carbon.json").read_text(encoding="utf-8"))
    need(cs["flags"]["paysync_locked"] is False, "paysync flag")
    need(any(j["confidentiality"] == "exec_band_L9" for j in cs["jobs"]), "no exec_band_L9 job")
    need(any(j.get("approvals") for j in cs["jobs"]), "no approvals")
    ss = json.loads((ROOT / "seed/silico.json").read_text(encoding="utf-8"))
    need(len(ss["bench_rolloffs"]) == 6, "bench rolloffs")
    need({s["status"] for s in ss["submittals"]} == {"INTERVIEW_FINAL", "SUBMITTED", "OFFER_ACCEPTED", "PLACED"}, "lock submittals")
    # the shared pool: 6 pods, 10-12 demands, 40-60 engineers, one demand not yet ranked, shortlists name ranked files and real guest actions
    need(len(ss["pods"]) == 6 and 10 <= len(ss["jobs"]) <= 12, f"pods/jobs {len(ss['pods'])}/{len(ss['jobs'])}")
    need(40 <= len(ss["candidates"]) <= 60, f"engineers {len(ss['candidates'])}")
    need(sum(1 for j in ss["jobs"] if not j["preloaded"]) == 1, "exactly one demand with no preloaded CVs")
    need(sum(1 for c in ss["candidates"] if c["source_type"] == "external_agency" and c.get("agency_ownership_days")) == 3, "3 agency-owned")
    need(len({s["pod_id"] for s in ss["submittals"]}) >= 4, "locks spread over pods")
    pre = {j["id"]: set(j["preloaded"]) for j in ss["jobs"]}
    for j in ss["jobs"]:
        need(j["pod_id"] in {p["id"] for p in ss["pods"]}, f"{j['id']} pod")
    for sl in ss["shortlists"]:
        need(set(sl["files"]) <= pre[sl["job_id"]], f"shortlist {sl['job_id']}: file not preloaded")
        for lk in sl["links"]:
            for a in lk["answers"]:
                need(a["action"] in ("Request Interview", "Hold / Keep in Pool", "Pass") and 1 <= a["pos"] <= len(sl["files"]), f"shortlist answer {a}")
    need(len(ss["shortlists"]) == 3, "3 seeded shortlists")
    # pipeline sanity (optional if core present)
    try:
        import pipeline_check
        bad = pipeline_check.main(verbose=False)
        need(bad == 0, f"{bad} fixtures outside expected band (see pipeline_check.py)")
    except ImportError as e:
        print("pipeline check skipped:", e)

    if errors:
        print("FAIL")
        print("\n".join(" - " + e for e in errors))
        sys.exit(1)
    print(f"OK: {total} CVs, hero 4 pages, architect 6 pages, injection + scan verified")


if __name__ == "__main__":
    main()
