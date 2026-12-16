"""Second check (Sonnet, assess_v2) and the shortlist integrity gate, through the API.

Shapes, roles, dry run, skip when done, no mixing with the first pass, cache-only on live, the gate (flagged -> 409, cleared -> send,
confirmed + remove -> send), unavailable confirm, pending, refusal through the capped path, events, RLS, and the request the adapter sends."""
import threading
import time
import uuid
from pathlib import Path

import psycopg
import pytest
from ats_core.db import J
from ats_core.pipeline.assess import rules_data
from ats_core.pipeline.extract import AIRefusal
from ats_core.prices import cost_usd
from conftest import BASE, as_role, drop, make_client, wait_run
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
SONNET = "claude-sonnet-5-5"
JOB = "si-java"


class FakeSonnet:
    """Stands in for the second-check model: assess_v2 shape with a fit the test chooses. Counts calls; can block or refuse."""

    def __init__(self, fit=95, refuse=False):
        self.calls, self.fit, self.refuse, self.gate = 0, fit, refuse, None

    def assess(self, masked, crit, prompt_version):
        self.calls += 1
        if self.gate is not None:
            self.gate.wait(20)
        usage = {"tokens_in": 1000, "tokens_out": 300, "cost_usd": cost_usd(SONNET, 1000, 300)}
        if self.refuse:
            e = AIRefusal("refusal")
            e.usage = usage
            raise e
        assert prompt_version == "assess_v2"
        d = rules_data(masked.lines, crit)
        lid = [ln.id for ln in masked.lines if not ln.zone][1:2]
        fit = self.fit(masked) if callable(self.fit) else self.fit
        return {**d, "confidence": 0.9, "fit": fit, "fit_reason": "Years of backend work on payment systems", "fit_line_ids": lid, "usage": usage}


def events(c, name):
    return [e for e in c.get("/api/inspector/events").json() if e["name"] == name]


def ranked(c):
    return c.get(f"/api/jobs/{JOB}/ranked?include_bench=1").json()["rows"]


@pytest.fixture(scope="module")
def sp(tmp_path_factory):
    """Hermetic: a fixtures dir without ai_cache, so no recorded reply (first pass or second check) answers for the fake model."""
    fix = tmp_path_factory.mktemp("fx")
    for d in ("cvs", "seed", "intake", "expected"):
        if (ROOT / "fixtures" / d).exists():
            (fix / d).symlink_to(ROOT / "fixtures" / d)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FIXTURES_DIR", str(fix))
        app, _url, name = make_client("standalone")
        with TestClient(app) as c:
            as_role(c, "fde")
            assert c.post("/api/admin/reset?wait=1").status_code == 200
            r = c.post(f"/api/jobs/{JOB}/intake/pull")  # the feed brings CVs with possible manipulation
            if r.json().get("run_id"):
                wait_run(c, r.json()["run_id"])
            c.fake = FakeSonnet()
            app.state.engine.sp_ai = c.fake
            yield c
        drop(name)


def forget(c, ids):
    """Drop the second-check rows and their cached replies for these CVs, so the next check really asks the (fake) model."""
    from ats_core import second_pass as secondpass
    from ats_core.engine import criteria_of
    from ats_core.pipeline import assess_key

    with c.app.state.db.tx() as cur:
        cur.execute("DELETE FROM second_pass WHERE cv_id = ANY(%s)", (list(ids),))
        job = cur.execute("SELECT * FROM jobs WHERE id=%s", (JOB,)).fetchone()
        keys = [assess_key(secondpass._masked(cur, i)[0], criteria_of(job["criteria"]), SONNET, "assess_v2") for i in ids]
    c.app.state.engine.cache.delete(keys)


def flagged_and_clean(c, n_clean=2):
    rows = ranked(c)
    flagged = [r["cv_id"] for r in rows if r["integrity"]["status"] == "flagged"]
    clean = [r["cv_id"] for r in rows if r["integrity"]["status"] == "clear" and not r["keyword_only"] and r["screened_by"] == "ai"]
    return flagged, clean[:n_clean] if n_clean else clean


def test_tenant_and_rows_carry_the_second_check(sp):
    t = sp.get("/api/tenant").json()["second_pass"]
    assert t["enabled"] is True and t["model"] == SONNET and t["label"] == "Second check" and t["max_cvs"] == 20
    row = ranked(sp)[0]
    assert set(row["second_pass"]) >= {"status", "model", "label", "score", "band", "delta", "disagrees", "reasons", "integrity", "cost_usd", "cached", "at"}


def test_roles_limits_and_dry_run(sp):
    _, clean = flagged_and_clean(sp)
    url = f"/api/jobs/{JOB}/second-pass"
    sp.cookies.clear()
    assert sp.post(url, json={"cv_ids": clean}).status_code == 403
    assert as_role(sp, "pod_lead").post(url, json={"cv_ids": clean}).status_code == 403
    rc = as_role(sp, "recruiter")
    assert rc.post(url, json={"cv_ids": list(range(1, 22))}).status_code == 400
    assert rc.post(url, json={"cv_ids": []}).status_code == 400
    assert rc.post(url, json={"cv_ids": [999999]}).status_code == 404
    before = sp.fake.calls
    d = rc.post(url, json={"cv_ids": clean, "dry_run": True})
    assert d.status_code == 200 and d.json()["run_id"] is None and d.json()["n"] == len(clean)
    assert d.json()["estimate_usd"] == pytest.approx(len(clean) * sp.app.state.tenant.est_second_pass_per_cv(), abs=1e-4)
    assert sp.fake.calls == before and not events(as_role(sp, "fde"), "second_pass.started")


def test_manual_run_shapes_events_and_skip_when_done(sp):
    c = sp
    _, clean = flagged_and_clean(c)
    rc = as_role(c, "recruiter")
    r = rc.post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": clean})
    assert r.status_code == 202 and r.json()["n"] == len(clean) and r.json()["run_id"]
    assert wait_run(c, r.json()["run_id"])["status"] == "done"
    as_role(c, "fde")
    rows = {x["cv_id"]: x for x in ranked(c)}
    for i in clean:
        s = rows[i]["second_pass"]
        assert s["status"] == "done" and s["model"] == SONNET and s["model_name"] == "Sonnet" and s["cached"] is False and s["cost_usd"] > 0
        assert s["delta"] == s["score"] - rows[i]["score"] and isinstance(s["disagrees"], bool)
        assert s["reasons"] and all(set(x) >= {"text", "line_ids"} for x in s["reasons"])
        ev = c.get(f"/api/cvs/{i}?job_id={JOB}").json()
        assert ev["second_pass"]["score"] == s["score"]
        ids = {ln["id"] for ln in ev["lines"]}
        assert all(lid in ids for x in s["reasons"] for lid in x["line_ids"])
    started, fin = events(c, "second_pass.started")[-1], events(c, "second_pass.finished")[-1]
    assert started["props"]["trigger"] == "manual" and started["props"]["model"] == SONNET and started["actor"] == "recruiter"
    assert fin["props"]["n"] == len(clean) and fin["level"] == "cost" and fin["cost_usd"] > 0 and "Second check" in fin["summary"]
    assert "malicious" not in fin["summary"].lower()
    m = c.get("/api/inspector/metrics").json()["second_pass"]
    assert m["spent_usd"] > 0 and m["calls"] >= len(clean)
    calls = c.fake.calls
    again = as_role(c, "recruiter").post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": clean})
    as_role(c, "fde")
    assert again.status_code == 202 and again.json()["run_id"] is None and again.json()["already_done"] == len(clean)
    assert c.fake.calls == calls


def test_second_check_never_moves_the_first_pass(sp):
    """No mixing: a second check that disagrees wildly changes no first-pass score, band or position."""
    c = sp
    before = [(r["cv_id"], r["score"], r["band"]) for r in ranked(c)]
    c.fake.fit = lambda masked: 5 if len(masked.lines) % 2 else 99
    try:
        todo = [cv for cv, *_ in before if c.get(f"/api/cvs/{cv}?job_id={JOB}").json()["second_pass"]["status"] == "none"][:20]
        r = as_role(c, "recruiter").post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": todo})
        as_role(c, "fde")
        wait_run(c, r.json()["run_id"])
    finally:
        c.fake.fit = 95
    after = ranked(c)
    assert [(r["cv_id"], r["score"], r["band"]) for r in after] == before
    assert any(r["second_pass"]["disagrees"] for r in after)
    with c.app.state.db.tx() as cur:  # stored first-pass scores untouched
        cur.execute("SELECT count(*) AS n FROM ai_calls WHERE screened_by='second_pass'")
        assert cur.fetchone()["n"] > 0


def test_gate_flagged_cleared_confirmed_and_remove(sp):
    c = sp
    flagged, clean = flagged_and_clean(c, 1)
    a, b = flagged[0], flagged[1]
    sl = c.post("/api/shortlists", json={"job_id": JOB, "cv_ids": [a, b, *clean]}).json()
    assert sl["second_pass"]["run_id"] is not None or sl["second_pass"]["already_done"] == 3
    view = c.get(f"/api/shortlists/{sl['id']}").json()
    assert view["check"]["status"] == "failed"
    assert {x["cv_id"] for x in view["check"]["reasons"]} == {a, b} and len(view["check"]["reasons"]) == 2  # one reason per CV
    assert all(it["second_pass"]["status"] == "done" for it in view["items"])
    body = {"expiry_hours": 24, "confirm_keyword_only": True, "confirm_unchecked": True}
    r = c.post(f"/api/shortlists/{sl['id']}/links", json=body)
    assert r.status_code == 409 and r.json()["needs_review"] is True and r.json()["check"]["status"] == "failed"
    blocked = events(c, "shortlist.check_failed")[-1]
    assert blocked["level"] == "guard" and "possible manipulation" in blocked["summary"] and "malicious" not in blocked["summary"].lower()
    rc = as_role(c, "recruiter")
    scope = rc.get(f"/api/cvs/{a}?job_id={JOB}").json()["integrity"]["review_scope"]
    assert rc.post(f"/api/cvs/{a}/integrity/review", json={"decision": "cleared", "note": "checked", "review_scope": scope}).status_code == 200
    assert rc.post(f"/api/cvs/{b}/integrity/review", json={"decision": "confirmed", "note": "instruction to the AI"}).status_code == 200
    as_role(c, "fde")
    view = c.get(f"/api/shortlists/{sl['id']}").json()
    assert view["check"]["status"] == "failed" and [x["cv_id"] for x in view["check"]["reasons"]] == [b]
    assert next(it for it in view["items"] if it["cv_id"] == a)["second_pass"]["integrity"]["reviewed"]["decision"] == "cleared"
    assert c.post(f"/api/shortlists/{sl['id']}/links", json=body).status_code == 409
    c.cookies.clear()
    assert c.delete(f"/api/shortlists/{sl['id']}/items/{b}").status_code == 403
    as_role(c, "fde")
    gone = c.delete(f"/api/shortlists/{sl['id']}/items/{b}")
    assert gone.status_code == 200 and [it["cv_id"] for it in gone.json()["items"]] == [a, *clean]
    assert gone.json()["check"]["status"] == "passed"
    ok = c.post(f"/api/shortlists/{sl['id']}/links", json=body)
    assert ok.status_code == 200 and ok.json()["check"]["status"] == "passed"
    assert events(c, "shortlist.check_passed")[-1]["props"]["shortlist_id"] == sl["id"]
    late = c.delete(f"/api/shortlists/{sl['id']}/items/{a}")  # a link exists: the shortlist no longer changes under the guest
    assert late.status_code == 409 and late.json()["link_exists"] is True


def test_clearance_expires_when_the_second_check_adds_a_finding(sp):
    c = as_role(sp, "fde")
    flagged, clean = flagged_and_clean(c, 1)
    cv = flagged[-1]
    assert c.post(f"/api/cvs/{clean[0]}/integrity/review", json={"decision": "cleared"}).status_code == 409
    sl = c.post("/api/shortlists", json={"job_id": JOB, "cv_ids": [cv]}).json()
    review_url = f"/api/cvs/{cv}/integrity/review"
    scope = c.get(f"/api/cvs/{cv}").json()["integrity"]["review_scope"]
    assert c.post(review_url, json={"decision": "cleared", "review_scope": scope}).status_code == 200
    assert c.get(f"/api/shortlists/{sl['id']}").json()["check"]["status"] == "passed"
    finding = {"kind": "truncated", "label": "Only part of the CV was read", "line_refs": []}
    try:
        with c.app.state.db.tx() as cur:
            cur.execute("INSERT INTO second_pass(job_id, cv_id, status, model, prompt_version, findings)"
                        " VALUES (%s,%s,'done',%s,'assess_v2',%s) RETURNING id", (JOB, cv, SONNET, J([finding])))
            added = cur.fetchone()["id"]
        changed = c.get(f"/api/cvs/{cv}").json()["integrity"]
        assert changed["reviewed"] is None and changed["review_scope"] != scope
        r = c.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_unchecked": True, "confirm_keyword_only": True})
        assert r.status_code == 409 and r.json()["needs_review"]
        assert c.post(review_url, json={"decision": "cleared", "review_scope": scope}).status_code == 409
        assert c.post(review_url, json={"decision": "cleared", "review_scope": changed["review_scope"]}).status_code == 200
        assert c.get(f"/api/shortlists/{sl['id']}").json()["check"]["status"] == "passed"
    finally:
        with c.app.state.db.tx() as cur:
            cur.execute("DELETE FROM second_pass WHERE id=%s", (added,))
            cur.execute("DELETE FROM integrity_reviews WHERE cv_id=%s AND finding_scope=ANY(%s)", (cv, [scope, changed["review_scope"]]))


def test_shortlist_check_failed_event_when_checks_come_in(sp):
    c = sp
    flagged, _ = flagged_and_clean(c)
    forget(c, [flagged[2]])
    sl = c.post("/api/shortlists", json={"job_id": JOB, "cv_ids": [flagged[2]]}).json()
    assert sl["second_pass"]["run_id"]
    ev = [e for e in events(c, "shortlist.check_failed") if e["props"]["shortlist_id"] == sl["id"]]
    assert ev and ev[0]["props"]["n"] == 1 and ev[0]["props"]["kinds"]


def test_unavailable_needs_confirm_and_records_the_send(sp):
    c = sp
    _, clean = flagged_and_clean(c, 0)
    fresh = [i for i in clean if c.get(f"/api/cvs/{i}?job_id={JOB}").json()["second_pass"]["status"] in ("none", "unavailable")][:2]
    if len(fresh) < 2:
        forget(c, clean[-2:])
        fresh = clean[-2:]
    c.post("/api/inspector/kill", json={"ai_on": False, "reason": "test"})
    try:
        calls = c.fake.calls
        notes = {str(i): "Manual work sample confirms equivalent experience" for i in fresh}
        sl = c.post("/api/shortlists", json={"job_id": JOB, "cv_ids": fresh, "rationales": notes}).json()
        assert c.fake.calls == calls
        assert all(it["second_pass"]["status"] == "unavailable" and it["second_pass"]["unavailable_reason"] == "ai_off" for it in sl["items"])
        assert sl["check"]["status"] == "unavailable" and sl["check"]["n"] == 2
        r = c.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_keyword_only": True})
        assert r.status_code == 409 and r.json()["needs_confirm_unchecked"] is True and r.json()["n"] == 2
        payload = {"expiry_hours": 24, "confirm_keyword_only": True, "confirm_unchecked": True}
        stale = c.post(f"/api/shortlists/{sl['id']}/links", json={**payload, "unchecked_reasons": {str(fresh[0]): "ai_off"}})
        assert stale.status_code == 409 and stale.json()["n"] == 2
        assert not c.get(f"/api/shortlists/{sl['id']}").json()["links"]
        with c.app.state.db.tx() as cur:
            last = cur.execute("SELECT coalesce(max(id),0) AS id FROM events").fetchone()["id"]
        r = c.post(f"/api/shortlists/{sl['id']}/links", json={**payload, "unchecked_reasons": {str(cv): "ai_off" for cv in fresh}})
        assert r.status_code == 200 and r.json()["unchecked_count"] == 2
        ev = next(e for e in c.get(f"/api/inspector/events?after={last}").json() if e["name"] == "shortlist.sent_unchecked")
        assert ev["props"]["n"] == 2 and ev["props"]["shortlist_id"] == sl["id"]
    finally:
        c.post("/api/inspector/kill", json={"ai_on": True})


def test_pending_blocks_the_send_until_the_checks_are_in(sp, monkeypatch):
    c = sp
    monkeypatch.delenv("ATS_SECOND_PASS_SYNC", raising=False)
    _, clean = flagged_and_clean(c, 0)
    pick = clean[:2]
    forget(c, pick)
    c.fake.gate = threading.Event()
    try:
        sl = c.post("/api/shortlists", json={"job_id": JOB, "cv_ids": pick}).json()
        assert sl["second_pass"]["pending"] == 2 and sl["check"]["status"] == "pending"
        r = c.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_keyword_only": True, "confirm_unchecked": True})
        assert r.status_code == 409 and r.json()["pending"] is True
    finally:
        c.fake.gate.set()
    for _ in range(100):
        if c.get(f"/api/shortlists/{sl['id']}").json()["check"]["status"] != "pending":
            break
        time.sleep(0.1)
    c.fake.gate = None
    assert c.get(f"/api/shortlists/{sl['id']}").json()["check"]["status"] == "passed"
    assert c.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_keyword_only": True}).status_code == 200


def test_refusal_goes_through_the_capped_path_with_no_other_model(sp):
    c = sp
    _, clean = flagged_and_clean(c, 0)
    cv = clean[-1]
    forget(c, [cv])
    c.fake.refuse = True
    try:
        r = c.post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": [cv]})
        wait_run(c, r.json()["run_id"])
    finally:
        c.fake.refuse = False
    s = c.get(f"/api/cvs/{cv}?job_id={JOB}").json()["second_pass"]
    assert s["status"] == "done" and s["score"] <= 54 and s["fallback_reason"] == "refusal"
    assert "ai_unassessed" in {f["kind"] for f in s["integrity"]["findings"]}
    with c.app.state.db.tx() as cur:  # billed refusal: its cost is counted, on the second-check model
        cur.execute("SELECT model, cost_usd FROM ai_calls WHERE screened_by='second_pass' AND cv_id=%s ORDER BY id DESC LIMIT 1", (cv,))
        row = cur.fetchone()
        assert row["model"] == SONNET and float(row["cost_usd"]) > 0


def test_live_replays_the_cache_only(sp, monkeypatch):
    """ATS_AUTOMATED_AI=off: no AI call, even on a person's request. A recorded reply replays at $0; anything else is unavailable (ai_off)."""
    from ats_core import second_pass as secondpass
    from ats_core.engine import criteria_of
    from ats_core.pipeline import assess_key

    c = sp
    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")
    _, clean = flagged_and_clean(c, 0)
    hit, miss = clean[0], clean[1]
    eng = c.app.state.engine
    forget(c, [hit, miss])
    with c.app.state.db.tx() as cur:
        job = cur.execute("SELECT * FROM jobs WHERE id=%s", (JOB,)).fetchone()
        m, _ = secondpass._masked(cur, hit)
    crit = criteria_of(job["criteria"])
    reply = {**FakeSonnet().assess(m, crit, "assess_v2"), "model": SONNET}
    reply.pop("usage")
    eng.cache.put(assess_key(m, crit, SONNET, "assess_v2"), reply)
    calls = c.fake.calls
    d = c.post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": [hit, miss], "dry_run": True}).json()
    assert d["cached"] == 1 and d["estimate_usd"] == 0 and d["cache_only"] is True
    spent = c.get("/api/inspector/metrics").json()["budget"]["spent_usd"]
    r = c.post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": [hit, miss]})
    wait_run(c, r.json()["run_id"])
    assert c.fake.calls == calls
    a = c.get(f"/api/cvs/{hit}?job_id={JOB}").json()["second_pass"]
    b = c.get(f"/api/cvs/{miss}?job_id={JOB}").json()["second_pass"]
    assert a["status"] == "done" and a["cached"] is True and a["cost_usd"] == 0
    assert b["status"] == "unavailable" and b["unavailable_reason"] == "ai_off" and "makes none" in b["unavailable_label"]
    assert c.get("/api/inspector/metrics").json()["budget"]["spent_usd"] == spent


def test_disabled_tenant_has_no_second_check():
    from ats_core.app import create_app
    from ats_core.config import load_tenant

    t = load_tenant("silico")
    t.raw.pop("second_pass", None)
    name = f"ats_t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(BASE, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    try:
        with TestClient(create_app(t, BASE.rsplit("/", 1)[0] + "/" + name)) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            assert "second_pass" not in c.get("/api/tenant").json()
            ids = [r["cv_id"] for r in c.get(f"/api/jobs/{JOB}/ranked").json()["rows"]][:2]
            assert c.post(f"/api/jobs/{JOB}/second-pass", json={"cv_ids": ids}).status_code == 404
            sl = c.post("/api/shortlists", json={"job_id": JOB, "cv_ids": ids}).json()
            assert sl["second_pass"] is None and sl["check"]["status"] in ("passed", "failed")
    finally:
        drop(name)


def test_second_pass_rows_follow_the_job_under_rls():
    app, _url, name = make_client("with_hcm")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            app.state.engine.sp_ai = FakeSonnet()
            db = app.state.db
            with db.tx("fde") as cur:
                cur.execute("SELECT id FROM jobs WHERE confidentiality<>'standard' LIMIT 1")
                jid = cur.fetchone()["id"]
                cur.execute("SELECT id FROM cv_documents WHERE job_id=%s LIMIT 2", (jid,))
                ids = [r["id"] for r in cur.fetchall()]
            r = c.post(f"/api/jobs/{jid}/second-pass", json={"cv_ids": ids})
            assert r.status_code == 202
            wait_run(c, r.json()["run_id"])
            with db.tx("fde") as cur:
                cur.execute("SELECT count(*) AS n FROM second_pass WHERE job_id=%s", (jid,))
                assert cur.fetchone()["n"] >= len(ids)
            with db.tx("recruiter") as cur:
                cur.execute("SELECT count(*) AS n FROM second_pass WHERE job_id=%s", (jid,))
                assert cur.fetchone()["n"] == 0
            assert as_role(c, "recruiter").post(f"/api/jobs/{jid}/second-pass", json={"cv_ids": ids}).status_code == 404
            with db.tx(None) as cur:
                cur.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname='second_pass'")
                assert cur.fetchone() == {"relrowsecurity": True, "relforcerowsecurity": True}
    finally:
        drop(name)


def test_adapter_sends_effort_low_and_no_thinking(monkeypatch):
    """Sonnet 5.5 rejects disabled thinking with a 400: the request carries output_config.effort and no `thinking` field."""
    from ats_core.app import make_sp_ai
    from ats_core.config import load_tenant
    from ats_core.pipeline import MaskedDoc
    from ats_core.pipeline.parse import Line
    from ats_core.pipeline.score import Criteria

    monkeypatch.setenv("ATS_AI", "anthropic")
    ai = make_sp_ai(load_tenant("silico"))
    assert ai.model == SONNET and ai.effort == "low"
    sent = {}

    class Resp:
        stop_reason = "end_turn"
        usage = type("U", (), {"input_tokens": 10, "output_tokens": 5})()
        content = (type("B", (), {"type": "text", "text": '{"items": []}'})(),)

    class Client:
        class messages:
            @staticmethod
            def create(**kw):
                sent.update(kw)
                return Resp()

    ai._client = Client()
    ai.assess(MaskedDoc(lines=[Line(id="p1.L1", page=1, n=1, text="Java developer")], counts={}), Criteria("Dev", "backend", 3), "assess_v2")
    assert sent["model"] == SONNET and sent["output_config"]["effort"] == "low" and "thinking" not in sent
    assert sent["output_config"]["format"]["schema"]["required"][-3:] == ["fit", "fit_reason", "fit_line_ids"]


def _recorded(tenant: str, job: str, path: str):
    """A demo pair replayed from the real recorded second-check reply (fixtures/ai_cache): (Score with sort_by=fit, masked lines, criteria)."""
    import json

    from ats_core.config import load_tenant
    from ats_core.engine import criteria_of, guess_name, nonul
    from ats_core.pipeline import assess, mask, parse_file, score
    from ats_core.pipeline.extract import DictCache, NoAutomatedAI, PipelineCtx

    t = load_tenant(tenant)
    jobs = {j["id"]: j for j in json.loads((ROOT / "fixtures" / "seed" / f"{tenant}.json").read_text(encoding="utf-8"))["jobs"]}
    cache = DictCache()
    cache.d.update(json.loads((ROOT / "fixtures" / "ai_cache" / f"{tenant}.json").read_text(encoding="utf-8"))["entries"])
    name = path.rsplit("/", 1)[-1]
    doc = parse_file(name, (ROOT / "fixtures" / "cvs" / tenant / path).read_bytes())
    for ln in doc.lines:
        ln.text = nonul(ln.text)
    m = mask(doc, [guess_name(doc, name)], list(t.employer_aliases))
    crit = criteria_of(jobs[job]["criteria"])
    sp = t.second_pass
    ex = assess(m, crit, PipelineCtx(ai=NoAutomatedAI(), ai_enabled=True, fault=None, cache=cache, model=sp["model"], prompt=sp["prompt"]))
    assert ex.screened_by == "ai" and ex.cache_hit, "the recorded second-check reply is missing: rebuild with build_fixture_cache.py --second-pass"
    return score(ex, crit, m.lines, sort_by="fit"), m.lines, crit


def test_dense_work_bullet_is_not_possible_manipulation_in_the_second_check():
    """Recorded Sonnet reply for a clean senior Java CV cites a dense work bullet ("Spring Boot microservices and REST APIs, Kafka ...").
    The fit cap still applies (scorer rule), but it is not a finding: the shortlist with the best candidates must not fail.
    The real keyword stuffer (IT support CV with an 18-term list, 17 unsupported) is still reported."""
    from ats_core import integrity

    sc, lines, crit = _recorded("silico", "si-java", "nguyen-duc-anh-senior-java-spring.pdf")
    assert "keyword_block" in sc.flags
    assert integrity.report([], sc, lines, crit, [], strict_kb=True)["findings"] == []
    sc, lines, crit = _recorded("silico", "si-java", "intake/truong-gia-huy-it-support.pdf")
    kinds = {f["kind"] for f in integrity.report([], sc, lines, crit, [], strict_kb=True)["findings"]}
    assert "keyword_block" in kinds
