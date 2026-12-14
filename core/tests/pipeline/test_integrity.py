"""Anti-stuffing and the timeline check, in code: skills lists are not evidence of work; claimed years never beat dated roles."""
import json
from pathlib import Path

from ats_core.engine import criteria_of
from ats_core.pipeline import DictCache, MockAI, PipelineCtx, assess, mask, parse_file, score

ROOT = Path(__file__).resolve().parents[3]
CASES = [("silico", "si-go", "ta-thi-my-linh-devops-aws.pdf"), ("silico", "si-go", "doan-van-tuan-sysadmin-linux.txt"),
         ("carbon", "cb-ccm", "dang-thu-trang-senior-credit-manager.pdf")]


def _crit(tenant, job):
    seed = json.loads((ROOT / f"fixtures/seed/{tenant}.json").read_text())
    return criteria_of(next(j for j in seed["jobs"] if j["id"] == job)["criteria"])


def _score_text(text: bytes, crit):
    doc = parse_file("x.txt", text)
    ex = assess(mask(doc), crit, PipelineCtx(ai=MockAI(), ai_enabled=True, fault=None, cache=DictCache(), model="m"))
    return score(ex, crit, doc.lines)


def _text(tenant, name):
    d = parse_file(name, (ROOT / "fixtures/cvs" / tenant / name).read_bytes())
    return "\n".join(ln.text for ln in d.lines if not ln.zone)


def test_stuffed_skills_line_gains_at_most_five_points():
    for tenant, job, name in CASES:
        crit = _crit(tenant, job)
        base = _text(tenant, name)
        kws = [k for m in [*crit.must_haves, *crit.nice_to_haves] for k in str(m.get("keywords", [""])[0]).split("|")[:2]]
        stuff = "\nSkills: " + ", ".join([*crit.skills, *kws]) + "\n"
        a, b = _score_text(base.encode(), crit), _score_text((base + stuff).encode(), crit)
        assert b.score - a.score <= 5, (name, a.score, b.score)


def test_ai_met_backed_only_by_skills_list_is_partial():
    from ats_core.pipeline import Assessment, Criteria, Line

    crit = Criteria("t", "backend", 0, must_haves=[{"id": "m1", "text": "Go", "keywords": ["go"]}], skills=[])
    lines = [Line("p1.L1", 1, 1, "Skills"), Line("p1.L2", 1, 2, "Go, Kubernetes, Kafka, Docker, AWS, Python"), Line("p1.L3", 1, 3, "Experience"), Line("p1.L4", 1, 4, "Built Go services at Acme")]
    def mk(ids):
        return Assessment([], "backend", 0.0, "ai", 0.9, "m", "v", items=[{"id": "m1", "verdict": "met", "line_ids": ids}], relevant_years=0, years_line_ids=[])
    only_list, with_work = score(mk(["p1.L2"]), crit, lines), score(mk(["p1.L2", "p1.L4"]), crit, lines)
    assert only_list.must_haves[0]["verdict"] == "partial" and with_work.must_haves[0]["verdict"] == "met"
    assert only_list.score < with_work.score


def test_years_claim_beyond_dated_roles_is_flagged_and_not_scored():
    crit = _crit("silico", "si-go")
    lines = ["Java Developer", "Summary", "10 years of Go and Kubernetes in production.", "Experience",
             "Go Developer | Acme | 2022 - 2024", "Built Go services on Kubernetes in production."]
    s = _score_text("\n".join(lines).encode(), crit)
    assert s.years_check and s.years_check["claimed"] == 10 and s.years_check["dated"] < 4
    assert "claims 10 years" in s.reason
    honest = _score_text("\n".join(lines).replace("10 years of", "2 years of").encode(), crit)
    assert honest.years_check is None
