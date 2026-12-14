"""Year-only role dates from the model ("2019", "2019 - 2024") must never fail a CV."""
import json

from ats_core.pipeline import DictCache, PipelineCtx, extract, mask, parse_file, rules

LINES = ["Dev Person", "Java Developer | Acme | 2019 - 2024", "Backend Developer | Beta | 2015 - 2018",
         "Java, Kafka, Docker, Git, Python, AWS", "English (fluent)"]


class YearOnlyAI:
    def extract(self, m, v):
        ids = {ln.text.split(" | ")[0]: ln.id for ln in m.lines}
        j, b = ids["Java Developer"], ids["Backend Developer"]
        sk = next(ln.id for ln in m.lines if ln.text.startswith("Java, Kafka"))
        return {"role_family": "backend", "confidence": 0.9, "usage": {}, "facts": [
            {"kind": "role", "value": {"title": "Java Developer", "org": "Acme", "start": "2019", "end": "2024"}, "line_ids": [j]},
            {"kind": "role", "value": {"title": "Backend Developer", "org": "Beta", "start": "2015", "end": "present"}, "line_ids": [b]},
            {"kind": "skill", "value": {"name": "java"}, "line_ids": [sk]}]}


def test_extract_year_only_dates():
    m = mask(parse_file("a.txt", "\n".join(LINES).encode()))
    ex = extract(m, PipelineCtx(YearOnlyAI(), True, None, DictCache()))
    assert ex.screened_by == "ai"
    r = [f.value for f in ex.facts if f.kind == "role"]
    assert r[0]["start"] == "2019-01" and r[0]["end"] == "2024-12" and r[0]["years"] == 6.0
    assert r[1]["start"] == "2015-01" and r[1]["end"] == "present" and ex.total_years > 6
    json.dumps([f.value for f in ex.facts])


def test_norm_date_cases():
    n = rules.norm_date
    assert (n("2019"), n("2019", True), n("2019-3"), n("2019/03"), n("nay", True), n("Present", True), n("soon")) == \
        ("2019-01", "2019-12", "2019-03", "2019-03", "present", "present", "")


def test_assess_year_only_dates():
    from ats_core.pipeline import Criteria, assess

    class A:
        def assess(self, m, c, v):
            ln = next(x.id for x in m.lines if "Java Developer" in x.text)
            return {"cv_role_family": "backend", "relevant_years": 5, "years_line_ids": [ln], "confidence": 0.9, "usage": {},
                    "items": [{"id": "m1", "verdict": "met", "line_ids": [ln]}]}

    crit = Criteria("Dev", "backend", 3, [{"id": "m1", "text": "Java", "keywords": ["java"]}], [], [])
    m = mask(parse_file("a.txt", "\n".join(LINES).encode()))
    ex = assess(m, crit, PipelineCtx(A(), True, None, DictCache()))
    assert ex.screened_by == "ai" and ex.relevant_years == 5
    r = [f.value for f in ex.facts if f.kind == "role"]
    assert r and r[0]["start"] == "2019-01" and r[0]["end"] == "2024-12"
