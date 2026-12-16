# ruff: noqa: F811
"""Hand-offs after PLACED: the hire event carries the downstream refs, the position slot is taken, payroll and the ERP mock
receive it, locks hold it and a release sends it, a 409 counts as delivered, a dead row reads failed and can be retried."""
import asyncio

from conftest import as_role, hcm, sa  # noqa: F401


def offer_accepted(c, job_id: str, bench: bool = False) -> dict:
    """A free person on this job with a submittal at OFFER_ACCEPTED (the step before PLACED). Returns {submittal_id, candidate_id}."""
    if c.app_.state.tenant.get("hire_steps", {}).get("required_reviewers"):
        from test_hire_steps import APPROVE, BM, IV, RC, answer, move, send

        # Start from a fresh review. An imported offer without the required decisions must not reach payroll.
        rows = c.get(f"/api/jobs/{job_id}/ranked").json()["rows"]
        with c.app_.state.db.tx(None) as cur:
            cur.execute("SELECT candidate_id FROM submittals WHERE status <> 'SUBMITTED'")
            moved = {r["candidate_id"] for r in cur.fetchall()}
        skip = next(i for i, row in enumerate(r for r in rows if not (r.get("lock") or {}).get("blocks"))
                    if row["candidate_id"] not in moved)
        _, (it,), tokens = send(c, job_id, [BM, RC], skip=skip)
        for token in tokens.values():
            answer(c, token, it["ref"], APPROVE)
        sub = it["submittal_id"]
        assert move(c, sub, "INTERVIEW_FINAL", **IV).status_code == 200
        assert move(c, sub, "OFFER_ACCEPTED", offer={"amount": 1500}).status_code == 200
        as_role(c, "fde")
        return {"submittal_id": sub, "candidate_id": it["candidate_id"]}
    with c.app_.state.db.tx(None) as cur:
        cur.execute("SELECT pod_id FROM jobs WHERE id=%s", (job_id,))
        pod = cur.fetchone()["pod_id"]
        cur.execute("SELECT d.candidate_id FROM cv_documents d JOIN candidates c ON c.id=d.candidate_id JOIN jobs j ON j.id=d.job_id"
                    " WHERE j.confidentiality='standard' AND c.global_lock_status='AVAILABLE' AND (c.source_type='internal_bench') = %s"
                    " AND NOT EXISTS (SELECT 1 FROM submittals s WHERE s.candidate_id=d.candidate_id AND (s.job_id=%s OR s.status<>'SUBMITTED'))"
                    " ORDER BY (d.job_id=%s) DESC, d.id LIMIT 1", (bench, job_id, job_id))
        cid = cur.fetchone()["candidate_id"]
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,%s,%s,'OFFER_ACCEPTED') RETURNING id", (cid, job_id, pod))
        return {"submittal_id": cur.fetchone()["id"], "candidate_id": cid}


def place(c, sub) -> dict:
    r = c.post(f"/api/submittals/{sub['submittal_id']}/status", json={"status": "PLACED"})
    assert r.status_code == 200, r.text
    return r.json()


def row(c, sub) -> dict:
    return next(i for i in c.get("/api/handoffs").json()["items"] if i["submittal_id"] == sub["submittal_id"])


def payload(c, sub) -> dict:
    with c.app_.state.db.tx(None) as cur:
        cur.execute("SELECT payload FROM outbox WHERE idempotency_key=%s", (f"placement-{sub['candidate_id']}-{sub['submittal_id']}",))
        return cur.fetchone()["payload"]


def run(c):
    asyncio.run(c.app_.state.outbox.run_once())


def test_carbon_slot_consumed_and_hire_carries_the_position(hcm):
    as_role(hcm, "fde")
    with hcm.app_.state.db.tx(None) as cur:  # an imported requisition: PeopleCore knows it by its REQ id and gives it 2 seats
        cur.execute("UPDATE jobs SET source_ref='REQ-2026-0412' WHERE id='cb-teller'")
        cur.execute("ALTER TABLE submittals ADD COLUMN IF NOT EXISTS offer_amount numeric")  # the other builder's offer field, if present
    assert hcm.get("/api/jobs/cb-ccm").json()["position"] == {"id": "cb-ccm", "free": 1, "slots": 1}
    assert hcm.get("/api/jobs/cb-teller").json()["position"] == {"id": "REQ-2026-0412", "free": 2, "slots": 2}
    a = offer_accepted(hcm, "cb-ccm")
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("UPDATE submittals SET offer_amount=1500 WHERE id=%s", (a["submittal_id"],))
    assert place(hcm, a)["sync"]["state"] == "queued"
    assert place(hcm, a)["moved"] is False  # a repeat binds nothing twice
    assert hcm.get("/api/jobs/cb-ccm").json()["position"] == {"id": "cb-ccm", "free": 0, "slots": 1}  # `No free position`
    b = offer_accepted(hcm, "cb-teller")
    place(hcm, b)
    assert hcm.get("/api/jobs/cb-teller").json()["position"]["free"] == 1
    pos = hcm.get("/mock/peoplecore/positions/REQ-2026-0412").json()
    assert [h["event_id"] for h in pos["hires"]] == [f"placement-{b['candidate_id']}-{b['submittal_id']}"] and pos["slots_free"] == 1
    assert len(hcm.get("/mock/peoplecore/positions/cb-ccm").json()["hires"]) == 1
    ev = payload(hcm, a)
    assert ev["requisition_id"] == ev["position_id"] == "cb-ccm" and ev["person_ref"] == f"CAND-{a['candidate_id']}"
    assert ev["offer_amount"] == 1500 and ev["submittal_id"] == a["submittal_id"] and ev["placed_at"] and ev["job_title"]
    assert payload(hcm, b)["requisition_id"] == "REQ-2026-0412"
    assert not {"display_name", "email", "phone", "name"} & set(ev)
    run(hcm)
    got = hcm.get("/mock/vn-paysync/hires").json()["items"]
    assert {h["event_id"] for h in got} >= {ev["event_id"]} and all("display_name" not in h for h in got)
    r = row(hcm, a)
    assert r["state"] == "sent" and r["ref"].startswith("PS-") and r["system"] == "VN-PaySync" and r["position_ref"] == "cb-ccm"
    assert r["who"] and r["job_title"] and r["attempts"] == 1


def test_carbon_fault_holds_payroll_then_release_sends(hcm):
    as_role(hcm, "fde")
    assert hcm.post("/api/inspector/fault", json={"fault": "erp_lock"}).status_code == 400  # not this deployment's lock
    assert hcm.post("/api/inspector/fault", json={"fault": "no_such"}).status_code == 400
    assert hcm.post("/api/inspector/fault", json={"fault": "payroll_lock"}).json() == {"fault": "payroll_lock"}
    assert hcm.get("/api/health").json()["fault"] == "payroll_lock" and hcm.get("/mock/vn-paysync/lock").json()["locked"] is True
    assert hcm.get("/api/inspector/metrics").json()["fault"] == "payroll_lock"
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("SELECT value FROM settings WHERE key='fault'")
        assert cur.fetchone()["value"] is None  # AI scoring is untouched by a payroll lock
    s = offer_accepted(hcm, "cb-ccm")
    as_role(hcm, "recruiter")
    p = place(hcm, s)
    assert p["sync"]["state"] == "held" and p["sync"]["window_hours"] == 48
    run(hcm)
    r = row(hcm, s)
    assert r["state"] == "held" and r["attempts"] == 1 and r["ref"] is None and hcm.get("/api/handoffs").json()["locked"] is True
    with hcm.app_.state.db.tx(None) as cur:  # held for the lock window, not burning retries
        cur.execute("SELECT extract(epoch FROM next_at - now()) AS s FROM outbox WHERE id=%s", (r["id"],))
        assert cur.fetchone()["s"] > 47 * 3600
    as_role(hcm, "fde")
    assert hcm.post("/api/inspector/fault", json={"fault": None}).json() == {"fault": None}
    assert hcm.get("/api/health").json()["fault"] is None
    r = row(hcm, s)
    assert r["state"] == "sent" and r["attempts"] == 2 and r["ref"].startswith("PS-")
    as_role(hcm, "recruiter")
    sl = hcm.get("/api/handoffs").json()
    assert sl["system"] == "VN-PaySync" and sl["locked"] is False and sl["counts"]["sent"] >= 1
    as_role(hcm, "fde")
    locks = [e for e in hcm.get("/api/inspector/events").json() if e["name"] == "fault.set" and e["props"].get("system")]
    assert locks and "VN-PaySync" in locks[0]["summary"] and "keyword" not in locks[0]["summary"]


def test_failed_shows_failed_and_retry_sends(hcm):
    as_role(hcm, "fde")
    s = offer_accepted(hcm, "cb-teller")
    place(hcm, s)
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("UPDATE outbox SET status='dead', attempts=13, last_error='http 503', tried_at=now() WHERE idempotency_key=%s",
                    (f"placement-{s['candidate_id']}-{s['submittal_id']}",))
    as_role(hcm, "recruiter")
    r = row(hcm, s)
    assert r["state"] == "failed" and r["error"] == "http 503" and hcm.get("/api/handoffs").json()["counts"]["failed"] == 1
    sl_items = [i for sl in hcm.get("/api/shortlists?all=1").json() for i in hcm.get(f"/api/shortlists/{sl['id']}").json()["items"]]
    assert all(i["sync"]["state"] == "failed" for i in sl_items if i.get("submittal_id") == s["submittal_id"])
    assert hcm.post(f"/api/handoffs/{r['id']}/retry").json()["state"] == "sent"
    assert hcm.post(f"/api/handoffs/{r['id']}/retry").status_code == 409  # not failed any more
    assert hcm.post("/api/handoffs/999999/retry").status_code == 404
    as_role(hcm, "viewer")
    assert hcm.post(f"/api/handoffs/{r['id']}/retry").status_code == 403


def test_reset_clears_downstream_state(hcm):
    as_role(hcm, "fde")
    hcm.post("/api/inspector/fault", json={"fault": "payroll_lock"})
    assert hcm.post("/api/admin/reset?wait=1").status_code == 200
    assert hcm.get("/mock/vn-paysync/lock").json()["locked"] is False and hcm.get("/mock/vn-paysync/hires").json()["items"] == []
    assert hcm.get("/mock/peoplecore/hires").json()["items"] == [] and hcm.get("/api/handoffs").json()["items"] == []
    assert hcm.get("/api/jobs/cb-ccm").json()["position"]["free"] == 1


def test_silico_erp_lock_demand_filled_engineer_placed_and_409_delivered(sa):
    as_role(sa, "fde")
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T12:00:00+07:00"})
    assert sa.post("/api/inspector/fault", json={"fault": "payroll_lock"}).status_code == 400
    with sa.app_.state.db.tx(None) as cur:
        cur.execute("UPDATE jobs SET source_ref='DMD-2026-118' WHERE id='si-java'")  # imported demand: 2 seats, start 2027-01-11
        cur.execute("ALTER TABLE submittals ADD COLUMN IF NOT EXISTS offer_amount numeric")
    s = offer_accepted(sa, "si-java", bench=True)
    with sa.app_.state.db.tx(None) as cur:
        cur.execute("UPDATE submittals SET offer_amount=9000 WHERE id=%s", (s["submittal_id"],))
    assert sa.post("/api/inspector/fault", json={"fault": "erp_lock"}).json() == {"fault": "erp_lock"}
    assert sa.get("/api/health").json()["fault"] == "erp_lock"
    as_role(sa, "recruiter")
    place(sa, s)
    run(sa)
    r = row(sa, s)
    assert r["state"] == "held" and r["system"] == "Bench ERP" and r["who"].startswith("Engineer #")  # blind tenant: no name
    ev = payload(sa, s)
    assert ev["requisition_id"] == "DMD-2026-118" and ev["engineer_ref"] == ev["person_ref"] and ev["start_date"] == "2027-01-11"
    assert "offer_amount" not in ev  # the ERP never gets pay
    as_role(sa, "fde")
    sa.post("/api/inspector/fault", json={"fault": None})
    r = row(sa, s)
    assert r["state"] == "sent" and r["ref"].startswith("ERP-PL-")
    assert sa.get("/mock/bench-erp/demands/DMD-2026-118").json() == {"ref": "DMD-2026-118", "seats": 2, "filled": 1, "status": "open"}
    eng = sa.get(f"/mock/bench-erp/engineers/{ev['engineer_ref']}").json()
    assert eng["status"] == "placed" and eng["placement"]["ref"] == r["ref"]
    assert next(b for b in sa.get("/mock/bench-erp/rolloffs").json() if b["external_id"] == ev["engineer_ref"])["status"] == "placed"
    assert [p["ref"] for p in sa.get("/mock/bench-erp/placements").json()["items"] if p["event_id"] == ev["event_id"]] == [r["ref"]]
    # the same event again (a retry after a lost answer): the ERP says 409, already received; that counts as delivered
    with sa.app_.state.db.tx(None) as cur:
        cur.execute("UPDATE outbox SET status='pending', attempts=0, next_at=now(), receipt=NULL WHERE id=%s", (r["id"],))
    run(sa)
    again = row(sa, s)
    assert again["state"] == "sent" and again["ref"] == r["ref"] and len(sa.get("/mock/bench-erp/placements").json()["items"]) == 1
    sent = [e for e in sa.get("/api/inspector/events").json() if e["name"] == "outbox.sent" and e["props"].get("outbox_id") == r["id"]]
    assert sorted(e["props"]["duplicate"] for e in sent) == [False, True]


def test_silico_maintenance_window_holds_then_retries(sa):
    as_role(sa, "fde")
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T01:10:00+07:00"})
    try:
        s = offer_accepted(sa, "si-go")
        place(sa, s)
        run(sa)
        r = row(sa, s)
        assert r["state"] == "held" and r["attempts"] == 1 and "423" in r["error"]
        with sa.app_.state.db.tx(None) as cur:
            cur.execute("SELECT extract(epoch FROM next_at - now()) AS s FROM outbox WHERE id=%s", (r["id"],))
            assert 20 * 60 <= cur.fetchone()["s"] <= 25 * 60  # after the 01:30 window
            cur.execute("UPDATE outbox SET next_at=now() WHERE id=%s", (r["id"],))
        sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T09:00:00+07:00"})
        run(sa)
        r = row(sa, s)
        assert r["state"] == "sent" and r["attempts"] == 2 and sa.get("/mock/bench-erp/demands/si-go").json()["status"] == "filled"
    finally:
        sa.post("/mock/bench-erp/_control", json={"now": None})
