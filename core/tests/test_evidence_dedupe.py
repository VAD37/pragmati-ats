"""One line is quoted once: the same page and line twice in a row in a part's evidence reads as a bug."""
from ats_core.guest import _blind_parts
from ats_core.pipeline.parse import Line
from ats_core.pipeline.score import _evidence


def test_evidence_dedupes_by_line_in_order():
    a, b = Line(id="p1.L11", page=1, n=11, text="Built Kafka pipelines"), Line(id="p1.L12", page=1, n=12, text="Led a team of 5")
    again = Line(id="p1.L11", page=1, n=11, text="Built Kafka pipelines")
    ev = _evidence([a, again, b, again])
    assert [e["line_id"] for e in ev] == ["p1.L11", "p1.L12"]
    # the cap counts distinct lines, so a repeat does not eat a slot
    many = [Line(id=f"p1.L{i}", page=1, n=i, text=f"t{i}") for i in range(1, 8)]
    assert len(_evidence([many[0], many[0], *many[1:]])) == 4


def test_guest_parts_dedupe():
    from types import SimpleNamespace
    ev = {"line_id": "p1.L11", "quote": "Built Kafka pipelines"}
    S = SimpleNamespace(parts=[{"part": "skills", "points": 5, "max": 10, "detail": "", "evidence": [ev, dict(ev)]}])  # only .parts is read
    out = _blind_parts(S, [{"id": "p1.L11", "text": "Built Kafka pipelines"}])
    assert len(out[0]["evidence"]) == 1
