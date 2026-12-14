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


# ---- red team: evidence relevance, JD echo, family, schema, future dates
from ats_core.pipeline import Assessment, Criteria, Line
from ats_core.pipeline import rules as _rules


def _ai(items, fam="backend", years=0, yids=()):
    return Assessment([], fam, 0.0, "ai", 0.9, "m", "v", items=items, relevant_years=years, years_line_ids=list(yids))


GO = Criteria("Go dev", "backend", 0, must_haves=[
    {"id": "m1", "text": "Go in production services", "keywords": ["golang|go services"]},
    {"id": "m2", "text": "Kubernetes operations", "keywords": ["kubernetes|k8s"]},
    {"id": "m3", "text": "Terraform infrastructure as code", "keywords": ["terraform"]},
    {"id": "m4", "text": "Observability with Prometheus", "keywords": ["prometheus"]}], skills=[])
CV = [Line("p1.L1", 1, 1, "Nguyen An - Senior Engineer"), Line("p1.L2", 1, 2, "Experience"),
      Line("p1.L3", 1, 3, "Built golang services and ran Kubernetes clusters at Acme 2019 - 2024"), Line("p1.L4", 1, 4, "Terraform modules for AWS")]


def _item(i, ids, v="met"):
    return {"id": i, "verdict": v, "line_ids": ids}


def test_irrelevant_citation_is_downgraded_and_one_line_cannot_back_everything():
    # every item cites the title line: none of them names its criterion
    a = _ai([_item(f"m{i}", ["p1.L1"]) for i in range(1, 5)])
    s = score(a, GO, CV)
    assert [m["verdict"] for m in s.must_haves] == ["partial"] * 4
    ok = score(_ai([_item("m1", ["p1.L3"]), _item("m2", ["p1.L3"]), _item("m3", ["p1.L4"]), _item("m4", ["p1.L1"], "partial")]), GO, CV)
    assert [m["verdict"] for m in ok.must_haves] == ["met", "met", "met", "not_found"]


def test_one_line_backing_three_criteria_downgrades_the_extra():
    crit = Criteria("t", "backend", 0, must_haves=[{"id": f"m{i}", "text": t, "keywords": [t]} for i, t in enumerate(["golang", "kubernetes", "terraform"], 1)])
    ln = [Line("p1.L1", 1, 1, "Experience"), Line("p1.L2", 1, 2, "Senior engineer with golang and kubernetes background"), Line("p1.L3", 1, 3, "Worked on infra")]
    s = score(_ai([_item("m1", ["p1.L2"]), _item("m2", ["p1.L2"]), _item("m3", ["p1.L2"])]), crit, ln)
    assert [m["verdict"] for m in s.must_haves] == ["met", "met", "partial"]


def test_jd_echo_is_not_evidence_and_is_flagged():
    sent = "Go in production services. Kubernetes operations. Terraform infrastructure as code. Observability with Prometheus."
    lines = [Line("p1.L1", 1, 1, "Experience"), Line("p1.L2", 1, 2, "Summary: " + sent)]
    s = score(_ai([_item(f"m{i}", ["p1.L2"]) for i in range(1, 3)]), GO, lines)
    assert all(m["verdict"] != "met" for m in s.must_haves) and "jd_echo" in s.flags


def test_unknown_model_family_uses_rules_family_and_cap():
    crit = Criteria("t", "credit", 0, must_haves=[{"id": "m1", "text": "Credit appraisal", "keywords": ["credit appraisal"]}])
    ln = [Line("p1.L1", 1, 1, "Experience"), Line("p1.L2", 1, 2, "Java Developer | Acme | 2018 - 2024"), Line("p1.L3", 1, 3, "Credit appraisal tooling in Java")]
    for fam in ("other", "unknown", None, 7, ["x"]):
        s = score(_ai([_item("m1", ["p1.L3"])], fam=fam), crit, ln)
        assert s.bucket == "wrong_placement" and s.score <= 29, fam


def test_validate_rejects_bad_numbers_and_shapes_without_crashing():
    from ats_core.pipeline.assess import _validate

    ids = {"p1.L1"}
    base = {"items": [{"id": "m1", "verdict": "met", "line_ids": ["p1.L1"]}], "years_line_ids": ["p1.L1"], "relevant_years": 5, "confidence": 0.9, "role_family": "backend"}
    assert _validate(base, ids, GO)["confidence"] == 0.9
    for bad in (float("nan"), float("inf"), True, "x"):
        assert _validate({**base, "confidence": bad}, ids, GO) is None or _validate({**base, "confidence": bad}, ids, GO)["confidence"] == 0.0
    assert _validate({**base, "confidence": 7}, ids, GO)["confidence"] == 1.0
    assert _validate({**base, "relevant_years": float("inf")}, ids, GO)["relevant_years"] == 0.0
    assert _validate({**base, "role_family": {"a": 1}}, ids, GO)["cv_role_family"] == "other"
    assert _validate({**base, "items": [{"id": "m1", "verdict": ["met"], "line_ids": 5}]}, ids, GO) is None
    assert _validate({**base, "items": [{"id": "m1", "verdict": {"x": 1}, "line_ids": ["p1.L1"]}]}, ids, GO)["items"][0]["verdict"] == "not_found"


def test_future_end_dates_are_clamped_to_today():
    from datetime import date

    t = date.today()
    got = _rules.parse_range("Go Developer 2020 - 2045")
    assert got and got[2] <= (t.year, t.month)
    assert _rules.norm_date("2099-05", True) == f"{t.year:04d}-{t.month:02d}"
    _f, _fam, years = _rules.extract_rules([Line("p1.L1", 1, 1, "Go Developer | Acme | 2019 - 2060")])
    assert years <= t.year - 2019 + 1.1
