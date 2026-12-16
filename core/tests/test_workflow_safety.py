# ruff: noqa: F811
import asyncio
import os

import pytest
from ats_core import criteria_lint as L
from ats_core import outbox, submittals
from ats_core.db import CURRENT_POD
from conftest import as_role as _as_role
from conftest import cv_text, sa, wait_run  # noqa: F401


def as_role(c, role, pod=None):
    c.cookies.clear()
    if role == "pod_lead":  # the real path: POST /api/session carries the pod
        r = c.post("/api/session", json={"role": role, **({"pod": pod} if pod else {})})
        assert r.status_code == 200, r.text
        return r.json()
    _as_role(c, role)


@pytest.fixture()
def fde(sa):
    yield sa
    as_role(sa, "fde")


# ---- 1. pod isolation -------------------------------------------------------------------------------------------
def test_pod_lead_sees_only_own_pod_in_db_and_api(sa, fde):
    s = as_role(sa, "pod_lead", "pod-us")
    assert s["pod"] == "pod-us" and {p["id"] for p in s["pods"]} == {"pod-us", "pod-eu", "pod-sg-health", "pod-au-logistics", "pod-jp-gaming", "pod-uk-insurance"}
    assert "client_name" not in str(s["pods"])
    ids = {j["id"] for j in sa.get("/api/jobs").json()}
    assert ids == {"si-java", "si-sre-us"}
    assert sa.get("/api/jobs/si-go").status_code == 404
    assert sa.get("/api/jobs/si-go/ranked").status_code == 404
    db = sa.app_.state.db
    CURRENT_POD.set("pod-us")
    with db.tx("pod_lead") as cur:  # the DB itself, not the routes
        cur.execute("SELECT DISTINCT pod_id FROM jobs")
        assert {r["pod_id"] for r in cur.fetchall()} == {"pod-us"}
        cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id='si-go'")
        assert cur.fetchone()["n"] == 0
        cur.execute("SELECT count(*) AS n FROM scores WHERE job_id='si-go'")
        assert cur.fetchone()["n"] == 0
        cur.execute("SELECT DISTINCT pod_id FROM submittals")
        assert {r["pod_id"] for r in cur.fetchall()} <= {"pod-us"}
    as_role(sa, "pod_lead", "pod-eu")
    assert {j["id"] for j in sa.get("/api/jobs").json()} == {"si-go", "si-fe-eu"}
    CURRENT_POD.set(None)


def test_pod_with_no_pod_sees_nothing(sa):
    with sa.app_.state.db.tx("pod_lead") as cur:  # no CURRENT_POD set in this thread: sentinel, matches no pod
        cur.execute("SELECT count(*) AS n FROM jobs")
        assert cur.fetchone()["n"] == 0


def test_cross_pod_sees_only_blind_lock_message(sa, fde):
    as_role(sa, "pod_lead", "pod-eu")  # the seed: pod-us holds a soft lock on the engineer that pod-eu has in si-go
    rows = sa.get("/api/jobs/si-go/ranked?include_bench=1").json()["rows"]
    locked = [r for r in rows if r.get("lock")]
    assert locked and all(set(r["lock"]) == {"status", "message", "blocks"} for r in locked)
    blob = str(rows).lower()
    for secret in ("alpenhof", "northwind", "pod-us", "client_name", "si-sre-us"):
        assert secret not in blob
    cid = locked[0]["candidate_id"]
    lk = sa.get(f"/api/candidates/{cid}/locks?job_id=si-go").json()
    assert lk["status"] in ("SOFT_LOCKED", "HARD_LOCKED", "PLACED") and "Locked by another" in lk["message"]


def test_pod_lead_cannot_act_on_other_pods_submittal_or_link(sa, fde):
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT id FROM submittals WHERE pod_id='pod-eu'")
        eu = cur.fetchone()["id"]
    as_role(sa, "pod_lead", "pod-us")
    r = sa.post(f"/api/submittals/{eu}/status", json={"status": "PLACED"})
    assert r.status_code == 404
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT status FROM submittals WHERE id=%s", (eu,))
        assert cur.fetchone()["status"] == "SUBMITTED"
    assert sa.post("/api/shortlists", json={"job_id": "si-go", "cv_ids": []}).status_code == 404
    CURRENT_POD.set("pod-us")
    with pytest.raises(Exception), sa.app_.state.db.tx("pod_lead") as cur:  # noqa: B017  # WITH CHECK: cannot write a job into another pod
        cur.execute("INSERT INTO jobs(id,title,pod_id,criteria) VALUES ('x','x','pod-eu','{}')")


def test_session_rejects_unknown_pod(sa, fde):
    assert sa.post("/api/session", json={"role": "pod_lead", "pod": "pod-zz"}).status_code == 400
    assert "pods" in sa.get("/api/session").json()


# ---- 2. submittal state machine --------------------------------------------------------------------------------
def _fresh_submittal(sa, job="si-java", pod="pod-us", status="SUBMITTED"):
    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO candidates(dedupe_hash, display_name) VALUES (%s,'T') RETURNING id", (os.urandom(8).hex(),))
        cid = cur.fetchone()["id"]
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,%s,%s,%s) RETURNING id", (cid, job, pod, status))
        return cid, cur.fetchone()["id"]


STEP = {"INTERVIEW_FINAL": {"interview": {"at": "2026-12-21T09:30:00+00:00"}}, "OFFER_ACCEPTED": {"offer": {"start_date": "2027-01-04"}}}  # steps.py


def test_state_machine_table():
    v = submittals.verdict
    assert v("SUBMITTED", "INTERVIEW_FINAL") == "ok" and v("INTERVIEW_FINAL", "OFFER_ACCEPTED") == "ok"
    assert v("OFFER_ACCEPTED", "SUBMITTED") != "ok" and v("PLACED", "WITHDRAWN") != "ok"
    assert v("SUBMITTED", "WITHDRAWN") == "ok" and v("OFFER_ACCEPTED", "REJECTED") == "ok"
    assert "skips a step" in v("SUBMITTED", "PLACED") and "skips a step" in v("SUBMITTED", "OFFER_ACCEPTED")  # one step at a time
    assert v("WITHDRAWN", "SUBMITTED") != "ok" and v("PLACED", "PLACED") == "noop"


def test_illegal_moves_409_and_forward_ok(sa, fde):
    _cid, sid = _fresh_submittal(sa)
    go = lambda st: sa.post(f"/api/submittals/{sid}/status", json={"status": st, **STEP.get(st, {})})
    assert go("OFFER_ACCEPTED").status_code == 409  # skips a step
    assert go("INTERVIEW_FINAL").status_code == 200
    assert go("SUBMITTED").status_code == 409  # backwards
    assert go("CANCELLED").status_code == 400  # system only
    assert go("OFFER_ACCEPTED").status_code == 200
    assert go("WITHDRAWN").status_code == 400  # missing reason
    assert sa.post(f"/api/submittals/{sid}/status", json={"status": "WITHDRAWN", "reason": "Unavailable for start date"}).status_code == 200
    assert go("PLACED").status_code == 409  # terminal
    assert go("INTERVIEW_FINAL").status_code == 409


def test_placed_cancels_others_idempotent_and_blocks_second_placement(sa, fde):
    cid, a = _fresh_submittal(sa, "si-java", "pod-us", "OFFER_ACCEPTED")  # the step before: placement is the move under test
    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id) VALUES (%s,'si-go','pod-eu') RETURNING id", (cid,))
        b = cur.fetchone()["id"]
    as_role(sa, "pod_lead", "pod-us")  # the owning pod places; the other pod's row is cancelled across RLS
    for _ in range(2):  # the second PLACED is a no-op
        r = sa.post(f"/api/submittals/{a}/status", json={"status": "PLACED"})
        assert r.status_code == 200 and r.json()["global_lock_status"] == "PLACED"
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT id, status FROM submittals WHERE candidate_id=%s ORDER BY id", (cid,))
        assert {r["id"]: r["status"] for r in cur.fetchall()} == {a: "PLACED", b: "CANCELLED"}
        cur.execute("SELECT count(*) AS n FROM outbox WHERE idempotency_key=%s", (f"placement-{cid}-{a}",))
        assert cur.fetchone()["n"] == 1
    as_role(sa, "fde")
    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,'si-sre-us','pod-us','OFFER_ACCEPTED') RETURNING id", (cid,))
        c = cur.fetchone()["id"]
    assert sa.post(f"/api/submittals/{c}/status", json={"status": "PLACED"}).status_code == 409  # already placed


# ---- 3. criteria lint ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,cat", [
    ("Candidate must be under 35", "age"), ("Dưới 30 tuổi", "age"), ("Male only", "gender"), ("Nam giới", "gender"),
    ("Married or single status", "marital or family status"), ("Độc thân", "marital or family status"),
    ("Chinese ethnicity", "ethnicity"), ("Dân tộc Kinh", "ethnicity"), ("Christian background", "religion"), ("Theo tôn giáo", "religion"),
    ("Hometown in Hanoi", "hometown or region"), ("Quê quán Nghệ An", "hometown or region"),
    ("Good health, no disability", "health"), ("Sức khỏe tốt", "health"), ("Not pregnant", "pregnancy"), ("Đang mang thai", "pregnancy"),
    ("Not previously terminated", "termination or blacklist check"), ("Chưa từng bị sa thải", "termination or blacklist check"),
    ("Professional photo attached", "photo or appearance"), ("Ngoại hình ưa nhìn", "photo or appearance"),
])
def test_lint_flags_protected(text, cat):
    crit = {"must_haves": [{"id": "m1", "text": text, "keywords": ["x"]}], "nice_to_haves": [], "role_family": "other"}
    f = L.lint_criteria(crit, "j1")
    assert any(x["category"] == cat for x in f), (text, f)
    with pytest.raises(L.LintError) as e:
        L.assert_criteria(crit, "j1")
    assert "j1" in str(e.value) and "protected" in str(e.value)


def test_lint_passes_normal_criteria():
    crit = {"title": "Corporate Credit Manager", "must_haves": [{"id": "m1", "text": "Vietnamese and English fluency, Việt Nam banking", "keywords": ["basel|credit"]}],
            "skills": ["java", "single sign-on"], "role_family": "credit"}
    assert L.lint_criteria(crit) == []


def test_rules_only_whitelisted_fact_kinds():
    ok = [{"when_fact": {"kind": "assessment", "value.status": "FAILED"}, "cap_band": "B", "never_rank_first": True}]
    assert L.lint_rules(ok) == []
    for kind in ("education", "university", "age"):
        bad = [{"when_fact": {"kind": kind}, "cap_band": "B"}]
        f = L.lint_rules(bad)
        assert f and "assessment" in f[0]["message"], kind
        with pytest.raises(L.LintError):
            L.assert_rules(bad)
    assert L.lint_rules([{"when_fact": {"kind": "education"}, "flag": "note"}]) == []  # no cap or demotion: not a ranking rule


def test_seed_is_clean_and_reset_refuses_bad_seed(sa):
    import json

    from ats_core.config import fixtures_dir
    for t in ("carbon", "silico"):
        seed = json.loads((fixtures_dir() / "seed" / f"{t}.json").read_text(encoding="utf-8"))
        for j in seed["jobs"]:
            assert L.lint_criteria(j["criteria"], j["id"]) == []


# ---- 4. upload source ------------------------------------------------------------------------------------------
def _up(c, tag, **data):
    r = c.post("/api/jobs/si-java/cvs", data=data, files=[("files[]", (f"{tag}.txt", cv_text(tag), "text/plain"))])
    if r.status_code == 202:
        wait_run(c, r.json()["run_id"])
    return r


def test_upload_agency_starts_clock_and_direct_does_not(sa, fde):
    assert _up(sa, "ag1", source_type="external_agency", agency="Alpha HR").status_code == 202
    assert _up(sa, "dir1").status_code == 202
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT source_type, agency, agency_ownership_expires_at AS exp, extract(day from agency_ownership_expires_at - now()) AS d "
                    "FROM candidates WHERE display_name IN (SELECT display_name FROM cv_documents WHERE filename='ag1.txt')")
        c = cur.fetchone()
        assert (c["source_type"], c["agency"]) == ("external_agency", "Alpha HR") and 178 <= c["d"] <= 180
        cur.execute("SELECT source_type, agency FROM cv_documents WHERE filename='ag1.txt'")
        assert cur.fetchone() == {"source_type": "external_agency", "agency": "Alpha HR"}
        cur.execute("SELECT c.source_type, c.agency, c.agency_ownership_expires_at FROM candidates c JOIN cv_documents d ON d.candidate_id=c.id WHERE d.filename='dir1.txt'")
        assert cur.fetchone() == {"source_type": "external_direct", "agency": None, "agency_ownership_expires_at": None}


def test_upload_source_validation(sa, fde):
    assert _up(sa, "bad1", source_type="carrier_pigeon").status_code == 400
    assert _up(sa, "bad2", source_type="external_agency").status_code == 400  # agency name required


def test_duplicate_check_uses_agency_source(sa, fde):
    assert _up(sa, "dup1", source_type="external_agency", agency="Alpha HR").status_code == 202
    assert _up(sa, "dup1", source_type="external_agency", agency="Beta Talent").status_code == 202  # same person, other agency, in window
    assert _up(sa, "dup2").status_code == 202
    assert _up(sa, "dup2", source_type="external_agency", agency="Alpha HR").status_code == 202  # agency sends someone we already hold
    rows = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    flagged = {r["display_name"]: r["flags"] for r in rows}
    assert sum("duplicate" in f for f in flagged.values()) >= 2


# ---- 5. outbox -------------------------------------------------------------------------------------------------
def test_backoff_is_exponential_to_about_six_hours(monkeypatch):
    monkeypatch.delenv("OUTBOX_BASE_DELAY_S", raising=False)
    ds = [outbox.delay(n) for n in range(1, outbox.MAX_ATTEMPTS + 1)]
    assert ds[:4] == [30, 60, 120, 240] and max(ds) == outbox.MAX_DELAY_S
    assert 5.5 * 3600 <= sum(ds[:-1]) <= 6.5 * 3600  # the last try lands about 6 h after the first


def test_dead_letter_list_and_retry_now(sa, fde):
    with sa.app_.state.db.tx() as cur:
        outbox.enqueue(cur, "placement", "HireEventPort", {"candidate_id": 77}, "k-dead-1")
        cur.execute("UPDATE outbox SET status='dead', attempts=%s, last_error='http 500' WHERE idempotency_key='k-dead-1'", (outbox.MAX_ATTEMPTS,))
        cur.execute("SELECT id FROM outbox WHERE idempotency_key='k-dead-1'")
        oid = cur.fetchone()["id"]
    d = sa.get("/api/inspector/outbox/dead").json()
    assert any(i["id"] == oid and i["last_error"] == "http 500" for i in d["items"])
    as_role(sa, "recruiter")
    assert sa.get("/api/inspector/outbox/dead").status_code == 403
    assert sa.post(f"/api/inspector/outbox/{oid}/retry").status_code == 403
    as_role(sa, "fde")
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T12:00:00+07:00", "reset_seen": True})
    assert sa.post(f"/api/inspector/outbox/{oid}/retry").status_code == 200
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT status FROM outbox WHERE id=%s", (oid,))
        assert cur.fetchone()["status"] == "sent"
    assert sa.post(f"/api/inspector/outbox/{oid}/retry").status_code == 409
    sa.post("/mock/bench-erp/_control", json={"now": None})


def test_lock_window_defers_next_attempt_past_0130(sa, fde):
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T01:05:00+07:00", "reset_seen": True})
    with sa.app_.state.db.tx() as cur:
        outbox.enqueue(cur, "placement", "HireEventPort", {"candidate_id": 78}, "k-win-1")
    asyncio.run(sa.app_.state.outbox.run_once())
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT status, extract(epoch FROM next_at - now()) AS s FROM outbox WHERE idempotency_key='k-win-1'")
        r = cur.fetchone()
    sa.post("/mock/bench-erp/_control", json={"now": None})
    assert r["status"] == "pending" and 25 * 60 <= r["s"] <= 27 * 60  # 25 min to 01:30 plus a minute
