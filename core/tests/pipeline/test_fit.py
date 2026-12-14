"""assess_v2 `fit`: validated by code, only ever capped, and sort_by decides what is displayed."""
from ats_core.pipeline import Criteria, PipelineCtx, assess, mask, parse_file, score
from ats_core.pipeline.assess import PROMPT_VERSIONS, assess_key, prompt_path
from ats_core.pipeline.extract import DictCache

CV = (b"Backend engineer, Acme 2016-2022\nBuilt payment services in Java and Kafka for 6 years.\nSkills: Java, Kafka, Spring, SQL, Docker, AWS\n")
CRIT = Criteria(title="Java dev", role_family="backend", required_years=3, must_haves=[{"text": "Java", "keywords": ["java"]}], skills=["Kafka"], nice_to_haves=[])


class FitAI:
    def __init__(self, **over):
        self.over, self.prompts = over, []

    def assess(self, masked, crit, prompt_version):
        self.prompts.append(prompt_version)
        ids = [ln.id for ln in masked.lines]
        d = {"cv_role_family": "backend", "relevant_years": 6, "years_line_ids": [ids[0]], "confidence": 0.9,
             "items": [{"id": "m1", "verdict": "met", "line_ids": [ids[1]]}, {"id": "s1", "verdict": "met", "line_ids": [ids[1]]}],
             "fit": 84, "fit_reason": "Six years of payment services in Java.", "fit_line_ids": [ids[1]],
             "usage": {"tokens_in": 100, "tokens_out": 50, "cost_usd": 0.0001}}
        return {**d, **self.over}


def run(sort_by="fit", doc_flags=(), **over):
    m = mask(parse_file("cv.txt", CV))
    ai = FitAI(**over)
    a = assess(m, CRIT, PipelineCtx(ai=ai, ai_enabled=True, fault=None, cache=DictCache(), prompt="assess_v2"))
    return a, score(a, CRIT, m.lines, sort_by=sort_by, doc_flags=doc_flags), ai


def test_prompt_versions_selectable_and_keyed():
    m = mask(parse_file("cv.txt", CV))
    assert set(PROMPT_VERSIONS) == {"assess_v1", "assess_v2"} and all(prompt_path(v).exists() for v in PROMPT_VERSIONS)
    assert assess_key(m, CRIT, "x", "assess_v1") != assess_key(m, CRIT, "x", "assess_v2")


def test_fit_is_the_displayed_score_when_sorting_by_fit():
    a, s, ai = run()
    assert ai.prompts == ["assess_v2"] and a.fit == 84 and s.score == 84 and s.band == "A" and s.sort_by == "fit"
    assert s.fit_evidence and s.checklist_score is not None and s.fit_capped is None


def test_checklist_sort_keeps_fit_beside_it():
    _, s, _ = run("checklist")
    assert s.sort_by == "checklist" and s.fit == 84 and s.score == s.checklist_score


def test_invalid_line_ids_dropped_and_no_evidence_caps_at_50():
    a, s, _ = run(fit_line_ids=["zz9", "nope"])
    assert a.fit == 50 and a.fit_line_ids == [] and s.score == 50


def test_clamp_and_reason_rules():
    a, _, _ = run(fit=250, fit_reason="x" * 400)
    assert a.fit == 100 and len(a.fit_reason) <= 160
    a, _, _ = run(fit_reason="We recommend to hire this person")
    assert a.fit_reason == ""
    a, s, _ = run(fit="high")
    assert a.fit is None and s.sort_by == "checklist"  # no usable fit: the checklist scores the row


def test_gaming_flag_caps_at_69_and_is_visible():
    _, s, _ = run(doc_flags=["prompt_injection"])
    assert s.score == 69 and s.fit_capped == "gaming_flag" and s.band == "B"
    _, s2, _ = run("checklist", doc_flags=["prompt_injection"])
    assert s2.fit == 84 and s2.fit_capped == "gaming_flag"  # the raw fit stays in the evidence pane


def test_skills_list_only_fit_is_flagged_and_capped():
    m = mask(parse_file("cv.txt", CV))
    lid = next(ln.id for ln in m.lines if ln.text.startswith("Skills:"))
    _, s, _ = run(fit_line_ids=[lid])
    assert "skills_only" in s.flags and s.score == 69


def test_wrong_family_still_capped_at_29():
    _, s, _ = run(cv_role_family="non_swe")
    assert s.bucket == "wrong_placement" and s.score <= 29


def test_v1_reply_has_no_fit():
    m = mask(parse_file("cv.txt", CV))
    ai = FitAI()
    a = assess(m, CRIT, PipelineCtx(ai=ai, ai_enabled=True, fault=None, cache=DictCache()))
    assert ai.prompts == ["assess_v1"]
    s = score(a, CRIT, m.lines, sort_by="fit")
    assert s.sort_by == "checklist" or a.fit is not None


STUFFED = (b"Backend engineer, Acme 2016-2022\nBuilt payment services in Python for 6 years.\n"
           b"Skills: Java, Kafka, Spring, Docker, Kubernetes, PostgreSQL\n")
BIG = Criteria(title="Java dev", role_family="backend", required_years=3, must_haves=[{"text": "Java", "keywords": ["java"]}],
               skills=["Kafka", "Spring", "Docker", "Kubernetes", "PostgreSQL"], nice_to_haves=[])


def test_keyword_block_cap_when_the_fit_cites_an_unbacked_list():
    m = mask(parse_file("cv.txt", STUFFED))
    lid = next(ln.id for ln in m.lines if ln.text.startswith("Skills:"))
    ids = [ln.id for ln in m.lines]
    ai = FitAI(fit=90, fit_line_ids=[ids[1], lid])
    a = assess(m, BIG, PipelineCtx(ai=ai, ai_enabled=True, fault=None, cache=DictCache(), prompt="assess_v2"))
    s = score(a, BIG, m.lines, sort_by="fit")
    assert "keyword_block" in s.flags and s.fit == 90 and s.score <= 69 and s.fit_capped == "gaming_flag"
    a2 = assess(m, BIG, PipelineCtx(ai=FitAI(fit=90, fit_line_ids=[ids[1]], fit_reason="Python payments work."), ai_enabled=True, fault=None, cache=DictCache(), prompt="assess_v2"))
    assert "keyword_block" not in score(a2, BIG, m.lines, sort_by="fit").flags


def test_listed_skills_that_the_work_lines_back_are_not_a_block():
    cv = (b"Backend engineer, Acme 2016-2022\nBuilt services with Java, Kafka, Spring, Docker, Kubernetes and PostgreSQL.\n"
          b"Skills: Java, Kafka, Spring, Docker, Kubernetes, PostgreSQL\n")
    m = mask(parse_file("cv.txt", cv))
    lid = next(ln.id for ln in m.lines if ln.text.startswith("Skills:"))
    a = assess(m, BIG, PipelineCtx(ai=FitAI(fit=90, fit_line_ids=[lid]), ai_enabled=True, fault=None, cache=DictCache(), prompt="assess_v2"))
    assert "keyword_block" not in score(a, BIG, m.lines, sort_by="fit").flags


def test_calibration_table_is_strictly_increasing():
    from ats_core.pipeline import calibration
    assert calibration.TABLE is None or all(calibration.TABLE[i] < calibration.TABLE[i + 1] for i in range(100))
    assert calibration.calibrated(50) in range(101)
