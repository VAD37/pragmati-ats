"""docs/ux/logs.md: PII-free events, plain sentences, cost rules."""
import json
import re

import pytest
from ats_core.telemetry import REGISTRY
from ats_core.telemetry.events import describe
from conftest import wait_run

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<!\d)(?:\+?84|0)[\s.-]?\d{2,3}[\s.-]?\d{3}[\s.-]?\d{3,4}(?!\d)")


def _run_demo(c):
    for j in c.get("/api/jobs").json():
        r = c.post(f"/api/jobs/{j['id']}/demo-batch")
        if r.status_code == 202:
            wait_run(c, r.json()["run_id"])


def _names(c):
    """Every name a fixture file or parsed CV could leak: display names, filename stems, and their leading tokens."""
    app = c.app_
    out = set()
    with app.state.db.tx(None) as cur:
        cur.execute("SELECT display_name, filename FROM cv_documents")
        for r in cur.fetchall():
            stem = re.sub(r"\.\w+$", "", r["filename"]).lower()
            out.add(stem)
            toks = [t for t in stem.split("-") if t not in ("scan",)]
            if len(toks) >= 3:
                out.add(" ".join(toks[:3]))
                out.add("-".join(toks[:3]))
            if r["display_name"] and len(r["display_name"]) > 5:
                out.add(r["display_name"].lower())
    return out


@pytest.mark.parametrize("which", ["sa", "hcm"])
def test_no_pii_in_events_or_stdout(which, request, capfd):
    c = request.getfixturevalue(which)
    c.post("/api/admin/reset?wait=1")
    capfd.readouterr()
    _run_demo(c)
    names = _names(c)
    assert names
    ev = c.get("/api/inspector/events").json()
    assert len(ev) > 5
    blob = "\n".join(json.dumps({"summary": e["summary"], "props": e["props"]}, ensure_ascii=False) for e in ev).lower()
    out = capfd.readouterr().out.lower()
    for n in names:
        assert n not in blob, f"name {n!r} in events"
        assert n not in out, f"name {n!r} on stdout"
    for text in (blob, out):
        assert not EMAIL.search(text)
        assert not PHONE.search(text)
    assert not any(k in e["props"] for e in ev for k in ("file", "filename"))
    # stdout shape: ICT offset, fixed field order, null cost for events with none
    lines = [json.loads(ln) for ln in out.splitlines() if ln.startswith("{")]
    assert lines
    for ln in lines:
        assert list(ln)[:4] == ["ts", "level", "summary", "cost_usd"]
        assert ln["ts"].endswith("+07:00")
    assert any(ln["cost_usd"] is None for ln in lines)


def test_cost_cache_and_folding(sa):
    ev = sa.get("/api/inspector/events").json()
    by = {}
    for e in ev:
        by.setdefault(e["name"], []).append(e)
    assert all(e["cost_usd"] is None for e in by.get("file.triaged", []))
    assert all(e["cost_usd"] is not None for e in by.get("ai.call", []))
    assert all(e["level"] == "cost" for e in by.get("ai.call", []))
    assert all(e["cached"] and e["cost_usd"] == 0 for e in by.get("extraction.cached", []))
    assert all(e["props"].get("folded") for e in by.get("guardrail.shown", []))
    # one fact one line: a cv has never both ai.call and extraction.cached in the same run
    seen = {(e["run_id"], e["cv_id"]) for e in by.get("extraction.cached", [])}
    assert not seen & {(e["run_id"], e["cv_id"]) for e in by.get("ai.call", [])}
    assert [e for e in by.get("run.finished", []) if re.match(r"Run \d+ done", e["summary"])]


def test_ui_cv_opened_ignored(sa):
    n = len([e for e in sa.get("/api/inspector/events").json() if e["name"] == "cv.opened"])
    assert sa.post("/api/events", json={"name": "cv.opened", "props": {"cv_id": 1}}).status_code == 400  # not a UI event any more
    assert len([e for e in sa.get("/api/inspector/events").json() if e["name"] == "cv.opened"]) == n


SAMPLE = {"n": 6, "cv_id": 12, "run_id": 3, "job_id": "x", "tokens_in": 3210, "tokens_out": 412, "latency_ms": 2300, "cost_usd": 0.0041,
          "counts": {"name": 3, "email": 2, "phone": 2}, "line_id": "p1.L14", "reason": "ai_timeout", "fault": "ai_timeout", "kind": "pii",
          "spent_usd": 5.01, "cap_usd": 5, "band": "A", "score": 78, "from": "B", "to": "A", "blind": True, "expiry_hours": 72, "action": "Hold",
          "ref": "2", "candidate_id": 7, "lock_status": "soft", "error": "boom", "where": "ingest", "ingest": "complete", "pages": 2,
          "failed": 0, "cache_hits": 2, "ai_calls": 4, "duration_s": 41, "attempts": 2, "max": 5, "next_s": 30, "removed": 14, "pct": 68, "jobs": 4}


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_describe_every_event(name):
    s = describe(name, SAMPLE, "recruiter", "Corporate Credit Manager Extremely Long Title")
    assert 0 < len(s) <= 90, s
    assert s != name
    assert not re.search(r"\.(pdf|docx?|txt)\b", s, re.IGNORECASE)
    assert not re.search(r"[0-9a-f]{8}", s)
    if name == "ai.call":
        assert "tokens in" in s


def test_templates_cover_registry():
    from ats_core.telemetry.registry import TEMPLATES
    assert set(TEMPLATES) == set(REGISTRY)
    assert all(len(t) > len(n) for n, t in TEMPLATES.items())
