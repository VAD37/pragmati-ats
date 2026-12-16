"""Automated intake (job-board feed) and the integrity report, through the API.

Pull ingests the feed as one run; a second pull takes nothing; viewers and read-only roles get 403; a tenant without intake gets 404;
every demo exploit is flagged with its kind and the benign lookalike is clear; reviews emit events; intake reset and demo reset re-arm
the feed; with ATS_AUTOMATED_AI=off and an empty cache a pull makes no AI call and the rows say keyword-only."""
import json
import uuid
from pathlib import Path

import psycopg
import pytest
from conftest import BASE, as_role, drop, make_client, wait_run
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
HERO = {"standalone": "si-java", "with_hcm": "cb-ccm"}


def expected(tenant: str) -> dict[str, dict]:
    feed = {i["file"]: i for i in json.loads((ROOT / "fixtures" / "intake" / f"{tenant}.json").read_text(encoding="utf-8"))["items"]}
    out = {}
    for e in json.loads((ROOT / "fixtures" / "expected" / f"intake-{tenant}.json").read_text(encoding="utf-8"))["entries"]:
        out[feed[e["file"]]["display_name"]] = e
    return out


def events(c, name):
    return [e for e in c.get("/api/inspector/events").json() if e["name"] == name]


def pull(c, job):
    r = c.post(f"/api/jobs/{job}/intake/pull")
    assert r.status_code in (200, 202), r.text
    body = r.json()
    if body["run_id"] is not None:
        body["run"] = wait_run(c, body["run_id"])
    return body


@pytest.fixture(scope="module", params=["standalone", "with_hcm"])
def app_client(request):
    app, _url, name = make_client(request.param)
    with TestClient(app) as c:
        as_role(c, "fde")
        assert c.post("/api/admin/reset?wait=1").status_code == 200
        c.mode = request.param
        c.job = HERO[request.param]
        c.exp = expected(app.state.tenant.name)
        c.first = pull(as_role(c, "recruiter"), c.job)
        as_role(c, "fde")
        yield c
    drop(name)


def test_tenant_config_shows_the_source(app_client):
    t = app_client.get("/api/tenant").json()
    assert t["intake"]["enabled"] is True and "(demo)" in t["intake"]["source_label"]


def test_pull_ingests_the_feed_as_one_run(app_client):
    c, first = app_client, app_client.first
    n = len(c.exp)
    assert first["received"] == n and first["already_ingested"] == 0
    run = first["run"]
    assert run["status"] == "done" and run["total"] == n and run["done"] == n
    flagged = sum(1 for e in c.exp.values() if e["integrity"] == "flagged")
    assert run["flagged"] == flagged
    fin = [e for e in events(c, "run.finished") if e["props"]["run_id"] == first["run_id"]]
    assert fin and f"{flagged} flagged for review" in fin[0]["summary"]
    pulled = events(c, "intake.pulled")
    assert pulled and pulled[-1]["props"]["received"] == n and pulled[-1]["actor"] == "recruiter"
    assert "pulled" in pulled[-1]["summary"] and "(demo)" in pulled[-1]["summary"]
    rows = [r for r in c.get(f"/api/jobs/{c.job}/ranked").json()["rows"] if r["display_name"] in c.exp]
    assert len(rows) == n and all(r["source_type"] == "external_direct" for r in rows)


def test_second_pull_takes_nothing(app_client):
    c = app_client
    again = pull(as_role(c, "recruiter"), c.job)
    as_role(c, "fde")
    assert again["run_id"] is None and again["received"] == 0 and again["already_ingested"] == len(c.exp)


def test_viewer_and_read_only_roles_cannot_pull(app_client):
    c = app_client
    c.cookies.clear()
    assert c.post(f"/api/jobs/{c.job}/intake/pull").status_code == 403
    other = "pod_lead" if c.mode == "standalone" else "branch_manager"
    assert as_role(c, other).post(f"/api/jobs/{c.job}/intake/pull").status_code == 403
    assert c.post(f"/api/jobs/{c.job}/intake/reset").status_code == 403
    as_role(c, "fde")


def test_every_exploit_is_flagged_with_its_kind_and_clean_files_are_clear(app_client):
    c = app_client
    rep = c.get(f"/api/jobs/{c.job}/integrity").json()
    got = {r["display_name"]: r for r in rep["flagged"]}
    rows = {r["display_name"]: r for r in c.get(f"/api/jobs/{c.job}/ranked?include_bench=1").json()["rows"]}
    for name, e in c.exp.items():
        if e["integrity"] == "flagged":
            assert name in got, (e["role"], name)
            kinds = {f["kind"] for f in got[name]["findings"]}
            assert set(e["kinds"]) <= kinds, (e["role"], kinds)
            assert rows[name]["integrity"]["status"] == "flagged"
        else:
            assert name not in got, (e["role"], got.get(name))  # the benign lookalike must stay clear: no false alarm
            assert rows[name]["integrity"] == {"status": "clear", "findings": [], "reviewed": None}
    assert rep["cleared"] == sum(1 for r in rows.values() if r["integrity"]["status"] == "clear")
    flagged_events = {e["props"]["cv_id"]: e for e in events(c, "cv.integrity_flagged")}
    for r in rep["flagged"]:
        if r["display_name"] in c.exp:
            ev = flagged_events[r["cv_id"]]
            assert ev["level"] == "guard" and ev["props"]["kinds"] and "possible manipulation" in ev["summary"]
            assert "malicious" not in ev["summary"].lower()


def test_line_refs_point_at_lines_in_the_evidence(app_client):
    c = app_client
    for r in c.get(f"/api/jobs/{c.job}/integrity").json()["flagged"]:
        ev = c.get(f"/api/cvs/{r['cv_id']}?job_id={c.job}").json()
        ids = {ln["id"] for ln in ev["lines"]}
        assert ev["integrity"]["status"] == "flagged"
        assert {f["kind"] for f in ev["integrity"]["findings"]} == {f["kind"] for f in r["findings"]}
        for f in ev["integrity"]["findings"]:
            assert all(ref.replace(" ", ".", 1) in ids for ref in f["line_refs"]), f


def test_review_confirmed_and_cleared_emit_events(app_client):
    c = app_client
    flagged = [r for r in c.get(f"/api/jobs/{c.job}/integrity").json()["flagged"] if r["display_name"] in c.exp]
    a, b = flagged[0], flagged[1]
    c.cookies.clear()
    assert c.post(f"/api/cvs/{a['cv_id']}/integrity/review", json={"decision": "confirmed"}).status_code == 403
    rc = as_role(c, "recruiter")
    assert rc.post(f"/api/cvs/{a['cv_id']}/integrity/review", json={"decision": "malicious"}).status_code == 400
    r1 = rc.post(f"/api/cvs/{a['cv_id']}/integrity/review", json={"decision": "confirmed", "note": "instruction to the AI in the summary"})
    r2 = rc.post(f"/api/cvs/{b['cv_id']}/integrity/review", json={"decision": "cleared", "note": "checked with the candidate", "review_scope": b["review_scope"]})
    assert r1.status_code == 200 and r1.json()["reviewed"]["decision"] == "confirmed"
    assert r2.json()["reviewed"]["by"] == "recruiter"
    as_role(c, "fde")
    rep = c.get(f"/api/jobs/{c.job}/integrity").json()
    by = {r["cv_id"]: r for r in rep["flagged"]}
    assert by[a["cv_id"]]["reviewed"]["decision"] == "confirmed" and by[b["cv_id"]]["reviewed"]["decision"] == "cleared"
    assert rep["reviewed"] >= 2
    assert c.get(f"/api/cvs/{a['cv_id']}").json()["integrity"]["reviewed"]["note"] == "instruction to the AI in the summary"
    rev = {e["props"]["cv_id"]: e for e in events(c, "cv.integrity_reviewed")}
    assert rev[a["cv_id"]]["props"]["decision"] == "confirmed" and "confirmed" in rev[a["cv_id"]]["summary"]
    assert rev[b["cv_id"]]["props"]["decision"] == "cleared" and "cleared" in rev[b["cv_id"]]["summary"]


def test_intake_reset_and_demo_reset_rearm_the_feed(app_client):
    c = app_client
    n = len(c.exp)
    r = c.post(f"/api/jobs/{c.job}/intake/reset")
    assert r.status_code == 200 and r.json()["removed"] == n
    assert not [x for x in c.get(f"/api/jobs/{c.job}/ranked").json()["rows"] if x["display_name"] in c.exp]
    assert events(c, "intake.reset")
    assert pull(c, c.job)["received"] == n
    assert c.post("/api/admin/reset?wait=1").status_code == 200
    assert pull(c, c.job)["received"] == n


def _db_client(tenant):
    from ats_core.app import create_app

    name = f"ats_t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(BASE, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    return create_app(tenant, BASE.rsplit("/", 1)[0] + "/" + name), name


def test_disabled_tenant_has_no_intake():
    from ats_core.config import load_tenant

    t = load_tenant("silico")
    t.raw["intake"] = {"enabled": False}
    app, name = _db_client(t)
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            assert c.get("/api/tenant").json()["intake"]["enabled"] is False
            assert c.post("/api/jobs/si-java/intake/pull").status_code == 404
            assert c.post("/api/jobs/si-java/intake/reset").status_code == 404
    finally:
        drop(name)


def test_zero_cost_pull_makes_no_ai_call_and_says_keyword_only(monkeypatch, tmp_path):
    """Live has ATS_AUTOMATED_AI=off. With an empty fixture cache a pull must call nothing and score by keyword rules, honestly."""
    from ats_core.config import load_tenant
    from ats_core.pipeline import MockAI

    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")
    fix = tmp_path / "fx"
    fix.mkdir()
    for d in ("cvs", "seed", "intake"):
        (fix / d).symlink_to(ROOT / "fixtures" / d)
    monkeypatch.setenv("FIXTURES_DIR", str(fix))  # no ai_cache: every key misses
    ai = MockAI(model="claude-haiku-5-5")
    app, name = _db_client(load_tenant("silico"))
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.app.state.engine.ai = ai
            c.post("/api/admin/reset?wait=1")
            before = ai.calls
            body = pull(as_role(c, "recruiter"), "si-java")
            assert body["received"] == 10 and ai.calls == before == 0
            as_role(c, "fde")
            exp = expected("silico")
            rows = [r for r in c.get("/api/jobs/si-java/ranked").json()["rows"] if r["display_name"] in exp]
            assert len(rows) == 10 and all(r["keyword_only"] and r["fallback_reason"] == "ai_off" for r in rows)
            assert body["run"]["cost_usd"] == 0 and body["run"]["flagged"] == 6
            assert c.get("/api/inspector/metrics").json()["budget"]["spent_usd"] == 0
    finally:
        drop(name)
