import json

from conftest import as_role, cv_text, wait_run


def upload(c, job_id, tag):
    r = c.post(f"/api/jobs/{job_id}/cvs", files=[("files[]", (f"{tag}.txt", cv_text(tag), "text/plain"))])
    assert r.status_code == 202
    return wait_run(c, r.json()["run_id"])


def first_job(c):
    return next(j for j in c.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]


def test_health_tenant_session(hcm):
    assert hcm.get("/api/health").json()["ok"]
    t = hcm.get("/api/tenant").json()
    assert t["tenant_mode"] == "with_hcm" and "roles" in t
    assert hcm.get("/api/session").json()["role"] == "fde"
    assert hcm.post("/api/session", json={"role": "nope"}).status_code == 400
    assert hcm.get("/api/tenant.js").text
    r = hcm.get("/api/core/manifest")
    assert r.status_code == 200
    m = r.json()
    assert m["method"] == "capability" and m["target"]["in_range"]
    for k in ("axes", "total_core_pct", "total_adapter_pct", "total_config_pct", "loc_view", "capabilities", "units", "target"):
        assert k in m, k
    assert {"axis", "core_pct", "adapter_pct", "config_pct", "carbon_pct", "silico_pct", "capabilities"} <= set(m["axes"][0])


def test_ranked_first_screen(sa):
    j = first_job(sa)
    r = sa.get(f"/api/jobs/{j}/ranked").json()
    assert r["rows"] and r["cost_usd"] == 0
    scores = [x["score"] for x in r["rows"]]
    assert scores[0] >= scores[-1]


def test_unknown_event_rejected(hcm):
    assert hcm.post("/api/events", json={"name": "made.up", "props": {}}).status_code == 400
    assert hcm.post("/api/events", json={"name": "band.viewed", "props": {}}).status_code == 200


def test_reweight_is_free_and_no_ai_call(sa):
    j = first_job(sa)
    ai = sa.app_.state.engine.ai
    calls, spent = ai.calls, sa.get("/api/inspector/metrics").json()["budget"]["spent_usd"]
    a = sa.get(f"/api/jobs/{j}/ranked?w_must=10&w_years=10&w_skills=10&w_nice=70").json()
    assert a["cost_usd"] == 0 and a["cached"] and a["weights"]["nice"] == 70
    assert ai.calls == calls
    assert sa.get("/api/inspector/metrics").json()["budget"]["spent_usd"] == spent
    ev = [e for e in sa.get("/api/inspector/events").json() if e["name"] == "list.filtered"]
    assert ev and ev[-1]["props"]["cost_usd"] == 0 and ev[-1]["summary"]


def test_kill_switch_rules_only(hcm):
    j = first_job(hcm)
    assert hcm.post("/api/inspector/kill", json={"ai_on": False, "reason": "test"}).json() == {"ai_on": False}
    run = upload(hcm, j, "kill1")
    row = next(r for r in hcm.get(f"/api/jobs/{j}/ranked").json()["rows"] if r["cv_id"] == run["items"][0]["cv_id"])
    assert row["screened_by"] == "rules_only"
    hcm.post("/api/inspector/kill", json={"ai_on": True})
    names = [e["name"] for e in hcm.get("/api/inspector/events").json()]
    assert "ai.off" in names and "ai.on" in names and "ai.fallback" in names


def test_fault_low_confidence_falls_back(sa):
    j = first_job(sa)
    assert sa.post("/api/inspector/fault", json={"fault": "low_confidence"}).json() == {"fault": "low_confidence"}
    run = upload(sa, j, "fault1")
    sa.post("/api/inspector/fault", json={"fault": None})
    cv = sa.get(f"/api/cvs/{run['items'][0]['cv_id']}").json()
    assert cv["extraction"]["screened_by"] == "rules_only" and cv["extraction"]["fallback_reason"] == "low_confidence"
    assert cv["masked_lines"] and "@" not in json.dumps(cv["masked_lines"])


def test_role_checks(hcm):
    as_role(hcm, "recruiter")
    try:
        assert hcm.post("/api/inspector/kill", json={"ai_on": True}).status_code == 403
        assert hcm.post("/api/inspector/fault", json={"fault": None}).status_code == 403
        assert hcm.post("/api/admin/reset?wait=1").status_code == 403
    finally:
        as_role(hcm, "fde")
    as_role(hcm, "admin")
    try:
        assert hcm.post("/api/inspector/fault", json={"fault": None}).status_code == 403
        assert hcm.post("/api/inspector/kill", json={"ai_on": True}).status_code == 200
    finally:
        as_role(hcm, "fde")


def test_estimate_modal(hcm, sa):
    j = first_job(hcm)
    e = hcm.post(f"/api/jobs/{j}/estimate", json={"n_files": 120}).json()
    assert e["cold"] and e["modal"] and e["ceiling_usd"] == 0.25
    assert hcm.post(f"/api/jobs/{j}/estimate", json={"n_files": 5}).json()["modal"]
    assert not sa.post(f"/api/jobs/{first_job(sa)}/estimate", json={"n_files": 120}).json()["modal"]


def test_guest_links(sa):
    j = first_job(sa)
    rows = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][:3]
    sl = sa.post("/api/shortlists", json={"job_id": j, "cv_ids": [r["cv_id"] for r in rows]}).json()
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 72, "blind": False, "confirm_keyword_only": True}).json()
    assert link["blind"] is True  # always blind by tenant config
    g = sa.get(f"/api/guest/{link['token']}")
    assert g.status_code == 200
    body = g.json()
    blob = json.dumps(body, ensure_ascii=False).lower()
    for r in rows:
        assert r["display_name"].lower() not in blob
        for part in r["display_name"].split():
            if len(part) > 3 and part.lower() != "minh":  # also a city name token
                assert part.lower() not in blob, part
    assert "@" not in blob and "+84" not in blob and "linkedin.com" not in blob and "github.com" not in blob
    assert all(p["residual_pii_scan"] == "PASS" for p in body["profiles"])
    assert sa.post(f"/api/guest/{link['token']}/answer", json={"ref": body["profiles"][0]["ref"], "action": "Request Interview"}).status_code == 200
    assert sa.post(f"/api/guest/{link['token']}/answer", json={"ref": "x", "action": "Approve Candidate"}).status_code == 400
    # revoked
    sa.post(f"/api/links/{link['id']}/revoke")
    assert sa.get(f"/api/guest/{link['token']}").status_code == 410
    # expired
    l2 = sa.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_keyword_only": True}).json()
    with sa.app_.state.db.tx(None) as cur:
        cur.execute("UPDATE guest_links SET expires_at = now() - interval '1 minute' WHERE id=%s", (l2["id"],))
    assert sa.get(f"/api/guest/{l2['token']}").status_code == 410
    assert sa.get("/api/guest/not-a-token").status_code == 404


def test_pod_lock_never_names_client(sa):
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT client_name FROM pods")
        clients = [r["client_name"].lower() for r in cur.fetchall()]
    locked = []
    for j in sa.get("/api/jobs").json():
        for r in sa.get(f"/api/jobs/{j['id']}/ranked").json()["rows"]:
            if r.get("lock"):
                locked.append((j["id"], r))
    assert locked, "seed should hold a pod lock"
    for jid, r in locked:
        assert r["lock"]["message"].startswith("Unavailable")
        blob = json.dumps(r).lower()
        assert not any(c in blob for c in clients) and "pod_lock" in r["flags"]
        lk = sa.get(f"/api/candidates/{r['candidate_id']}/locks?job_id={jid}").json()
        assert not any(c in json.dumps(lk).lower() for c in clients)
    assert "pod.lock_warned" in [e["name"] for e in sa.get("/api/inspector/events").json()]


def test_failed_assessment_rule(sa):
    rid = sa.post("/api/jobs/si-java/demo-batch").json()["run_id"]  # the FAILED Codility CV is preloaded; the batch adds the cold ones
    wait_run(sa, rid)
    rows = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    flagged = [r for r in rows if "assessment_failed" in r["flags"]]
    assert flagged, "fixture with a FAILED assessment must be flagged"
    assert all(r["bucket"] != "best_fit" for r in flagged)
    assert all(r["band"] == "B" and r["bucket"] == "good" and r["reason"].endswith("assessment FAILED (capped)") for r in flagged)
    assert "assessment_failed" not in rows[0]["flags"]


def test_bench_toggle(sa):
    j = "si-java"
    base = {r["cv_id"] for r in sa.get(f"/api/jobs/{j}/ranked").json()["rows"]}
    withb = sa.get(f"/api/jobs/{j}/ranked?include_bench=1").json()["rows"]
    assert len(withb) > len(base) and any("bench" in r["flags"] for r in withb)
    bench = [r for r in withb if "bench" in r["flags"]]
    assert len(bench) == 3, f"each bench roll-off CV that feeds si-java once (Long, Son, Khoi; preload + roll-off feed must not double it) (preload + roll-off feed must not double it): {len(bench)}"


def test_override_and_metrics(hcm):
    j = first_job(hcm)
    r = hcm.get(f"/api/jobs/{j}/ranked").json()["rows"][0]
    hcm.get(f"/api/cvs/{r['cv_id']}?job_id={j}")
    assert hcm.post(f"/api/cvs/{r['cv_id']}/override", json={"job_id": j, "band": "A", "reason": "reviewed by hand, strong fit"}).json() == {"ok": True}
    m = hcm.get("/api/inspector/metrics").json()
    assert m["override_rate"] and "roi" in m and "cost_per_cv_cold_usd" in m and "cost_per_eval_blended_usd" in m and m["roi"]["assumption"] is not None
    runs = hcm.get("/api/inspector/runs").json()
    assert runs and {"id", "cache_hits", "ai_calls", "duration_s"} <= set(runs[0])
    assert isinstance(hcm.get("/api/inspector/ai-calls").json(), list)
    ev = hcm.get("/api/inspector/events").json()
    assert all(e["summary"] and e["level"] in ("info", "cost", "warn", "guard") for e in ev)


def test_reset_async_returns_202(sa):
    import time

    r = sa.post("/api/admin/reset")
    assert r.status_code == 202 and r.json()["running"] is True
    for _ in range(100):
        if not sa.get("/api/admin/reset").json()["running"]:
            break
        time.sleep(0.3)
    else:
        raise AssertionError("reset never finished")
    assert sa.get("/api/admin/reset").json()["ok"] is True
    assert "demo.reset" in [e["name"] for e in sa.get("/api/inspector/events").json()]


def test_incomplete_package_does_not_report_success(sa, monkeypatch):
    import time

    from ats_core import reset

    monkeypatch.setattr(reset, "reset", lambda *args: {"demo_pool": {"ok": False}})
    assert sa.post("/api/admin/reset").status_code == 202
    for _ in range(100):
        status = sa.get("/api/admin/reset").json()
        if not status["running"]:
            break
        time.sleep(0.01)
    assert status == {"running": False, "ok": False}


def test_reset_deterministic(sa):
    def snap():
        return {j["id"]: [(r["display_name"], r["score"], r["band"]) for r in sa.get(f"/api/jobs/{j['id']}/ranked").json()["rows"]]
                for j in sa.get("/api/jobs").json()}
    sa.post("/api/admin/reset?wait=1")
    a = snap()
    assert sa.post("/api/admin/reset?wait=1").status_code == 200
    assert snap() == a and any(a.values())


def test_rating_event_accepted(hcm):
    assert hcm.post("/api/events", json={"name": "rating.given", "props": {"score": 4, "screen": "ranked"}}).status_code == 200


def test_guardrail_seed_flags():
    import json
    from pathlib import Path
    seeds = Path(__file__).resolve().parents[2] / "fixtures" / "seed"
    f = {t: [c["file"] for c in json.loads((seeds / f"{t}.json").read_text())["candidates"] if c.get("guardrail")] for t in ("carbon", "silico")}
    assert len(f["carbon"]) == 1 and len(f["silico"]) == 2


def test_metrics_after_guest_link(hcm):
    # Regression: time_to_shortlist comes back as Decimal; metrics must not 500 once a link exists.
    j = first_job(hcm)
    rows = hcm.get(f"/api/jobs/{j}/ranked").json()["rows"][:2]
    sl = hcm.post("/api/shortlists", json={"job_id": j, "cv_ids": [r["cv_id"] for r in rows]}).json()
    assert hcm.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 72, "blind": False}).status_code == 200
    m = hcm.get("/api/inspector/metrics")
    assert m.status_code == 200 and m.json()["time_to_shortlist_s"] is not None


def test_tenant_exposes_guest_and_permissions(hcm):
    t = hcm.get("/api/tenant").json()
    assert t["guest"]["reason_min"]["Decline"] == 20 and t["guest"]["always_blind"] is False
    assert "show_cost" in t["permissions"] and t["theme"] is None


def test_send_notices_from_ports(hcm):
    j = first_job(hcm)
    cv = hcm.get(f"/api/jobs/{j}/ranked").json()["rows"][0]["cv_id"]
    sid = hcm.post("/api/shortlists", json={"job_id": j, "cv_ids": [cv]}).json()["id"]
    assert hcm.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 24}).json()["notices"] == []
    hcm.post("/mock/vn-paysync/lock", json={"locked": True})
    try:
        n = hcm.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 24}).json()["notices"]
    finally:
        hcm.post("/mock/vn-paysync/lock", json={"locked": False})
    assert [x["kind"] for x in n] == ["sync_locked"]


def test_reset_preserves_warm_demo_batch_and_preloaded_cache(hcm):
    from ats_core import reset as resetmod

    s = hcm.app_.state
    seed = resetmod.read_seed(s.tenant)
    job = next(j for j in seed["jobs"] if j.get("demo_batch") and j.get("preloaded"))
    key = lambda f: s.engine.extraction_key(f, resetmod.cv_bytes(s.tenant, f), job["criteria"])
    pre, demo = key(job["preloaded"][0]), key(job["demo_batch"][0])
    assert pre != demo
    s.engine.cache.put(demo, {"model": "x", "cost_usd": 0.01})  # a rehearsal warmed the batch
    assert s.engine.cache.get(demo)
    hcm.post("/api/admin/reset?wait=1")
    assert s.engine.cache.get(demo) == {"model": "x", "cost_usd": 0.01}
    assert s.engine.cache.get(s.engine.cache.fixture_key(pre)) is not None


def test_display_names_never_file_names(sa):
    rows = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    assert rows and all(r["display_name"] and "-" not in r["display_name"] for r in rows)
    from ats_core.engine import Engine
    from ats_core.pipeline import parse_file

    d = parse_file("x.txt", b"Backend Engineer\nPython and SQL\n")
    assert Engine.display_name(d, {}, 7) == "Candidate 7"
    assert Engine.display_name(d, {"display_name": "Seed Name"}, 7) == "Seed Name"
    assert Engine.display_name(parse_file("scan.pdf", b""), {}, 2) == "Unread scan 2"


def test_guardrail_cases_visible_right_after_reset(sa):
    """Judges who never drop the batch must still see the injection CV and the FAILED Codility CV (preloaded, not cold)."""
    import json
    from pathlib import Path
    seeds = Path(__file__).resolve().parents[2] / "fixtures" / "seed"
    job = next(j for j in json.loads((seeds / "silico.json").read_text())["jobs"] if j["id"] == "si-java")
    for f in ("ha-minh-triet-appsec-engineer.pdf", "dinh-cong-minh-backend-engineer-codility-failed.pdf"):
        assert f in job["preloaded"] and f not in job["demo_batch"]
    assert job["demo_batch"], "the live drop beat keeps cold CVs"
    rows = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    flags = {fl for r in rows for fl in r["flags"]}
    assert "assessment_failed" in flags and "prompt_injection" in flags, flags
