import csv
import io
import itertools
import json
import re

from conftest import wait_run
from test_api import upload

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _job(c):
    return c.get("/api/jobs").json()[0]["id"]


def test_export_no_pii_and_shapes(sa):
    j = _job(sa)
    upload(sa, j, "exp1")
    r = sa.get("/api/telemetry/export?what=all&format=jsonl")
    assert r.status_code == 200
    assert "attachment; filename=\"ats-" in r.headers["content-disposition"] and "-all-" in r.headers["content-disposition"]
    assert not EMAIL.search(r.text), "email in export"
    kinds = {json.loads(line)["kind"] for line in r.text.splitlines()}
    assert kinds == {"meta", "events", "runs", "ai_calls", "metrics", "registry", "shared_core"}
    for what in ("events", "runs", "ai_calls"):
        t = sa.get(f"/api/telemetry/export?what={what}&format=json")
        assert not EMAIL.search(t.text) and "exp1.txt" not in t.text and "Test Person" not in t.text
    ev = sa.get("/api/telemetry/export?what=events&format=json").json()
    assert any(e["name"] == "file.triaged" and "cv-" in e["summary"] for e in ev)
    assert all("filename" not in e["props"] and "file" not in e["props"] for e in ev)


def test_export_csv_since_and_registry(sa):
    r = sa.get("/api/telemetry/export?what=events&format=csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert rows and {"name", "summary", "metric", "level", "cost_usd"} <= set(rows[0])
    assert sa.get("/api/telemetry/export?what=events&since=2999-01-01T00:00:00Z&format=json").json() == []
    assert sa.get("/api/telemetry/export?what=nope").status_code == 400
    assert sa.get("/api/telemetry/export?since=garbage").status_code == 400
    m = sa.get("/api/telemetry/export?what=metrics&format=json").json()
    assert "cache_hit_rate" in m[0] and "ai_on" in m[0]
    reg = sa.get("/api/telemetry/registry").json()
    names = {x["event"]: x for x in reg}
    assert names["ai.call"]["metric"] and names["run.finished"]["summary_template"]
    assert names["guardrail.shown"]["level"] == "guard"


def test_export_has_no_fixture_person_names(sa):
    """Upload real fixture CVs (file names are candidate names) and check no name or file name reaches the export."""
    from ats_core.config import fixtures_dir
    d = fixtures_dir() / "cvs" / sa.app_.state.tenant.name
    files = sorted(d.iterdir())[:3]
    j = _job(sa)
    r = sa.post(f"/api/jobs/{j}/cvs", files=[("files[]", (f.name, f.read_bytes(), "application/octet-stream")) for f in files])
    assert r.status_code == 202
    wait_run(sa, r.json()["run_id"])
    body = "\n".join(sa.get(f"/api/telemetry/export?what={w}&format=json").text for w in ("events", "runs", "ai_calls")).lower()
    body += sa.get("/api/telemetry/export?what=all&format=jsonl").text.lower()
    for f in files:
        stem = f.stem.lower()
        assert stem not in body and f.name.lower() not in body
        toks = stem.removeprefix("agency-").split("-")
        for a, b in itertools.pairwise(toks[:3]):
            assert f"{a} {b}" not in body and f"{a}-{b}" not in body, (a, b)
        assert not EMAIL.search(body)
