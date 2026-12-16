# ruff: noqa: F811
"""Reviewer flow: one link per named reviewer through the mock mail port, answers kept per reviewer, decided, submittals and the next step."""
import asyncio
import json
from datetime import datetime

import pytest
from conftest import as_role, hcm, sa, wait_run  # noqa: F401

OK = {"expiry_hours": 72, "blind": True, "confirm_keyword_only": True, "confirm_unchecked": True}
BM = {"audience": "Branch Manager", "email": "branch.manager@carbonbank.example"}
RC = {"audience": "Risk Committee", "email": "risk.committee@carbonbank.example"}
IV = {"interview": {"at": "2026-12-21T09:30:00+07:00", "place": "Branch 3, room 2"}}  # what the move to INTERVIEW_FINAL takes (steps.py)
START = {"offer": {"start_date": "2027-01-04"}}  # Silico's offer step: a start date, no amount


def approve(c, tokens, ref, action="Approve Candidate"):
    """Every reviewer link gives the approve answer for one person: the API's order rule (steps.py) lets them move on."""
    for t in tokens:
        assert c.post(f"/api/guest/{t}/answer", json={"ref": ref, "action": action}).status_code == 200


def clear_desk(c):
    """These tests send fresh people: drop the working desk a Carbon reset seeds (test_seed_desk.py covers it)."""
    with c.app_.state.db.tx(None) as cur:
        cur.execute("TRUNCATE submittals, guest_answers, guest_links, shortlist_items, shortlists RESTART IDENTITY CASCADE")


@pytest.fixture(autouse=True, scope="module")
def _no_desk(hcm):
    clear_desk(hcm)


def shortlist(c, job, n=2, skip=0):
    rows = [r for r in c.get(f"/api/jobs/{job}/ranked").json()["rows"] if not (r.get("lock") or {}).get("blocks")]
    rows = rows[skip:skip + n]  # a person locked for another pod cannot be sent: test_locks covers that refusal
    notes = {str(r["cv_id"]): "Manual review found equivalent experience" for r in rows if r["band"] in ("C", "D")}
    sl = c.post("/api/shortlists", json={"job_id": job, "cv_ids": [r["cv_id"] for r in rows], "rationales": notes}).json()
    clear_flags(c, sl)
    return sl, rows


def clear_flags(c, sl):
    for why in sl["check"]["reasons"] if sl["check"]["status"] == "failed" else []:
        scope = next(it["integrity"]["review_scope"] for it in sl["items"] if it["cv_id"] == why["cv_id"])
        review = {"decision": "cleared", "note": "checked by hand", "review_scope": scope}
        assert c.post(f"/api/cvs/{why['cv_id']}/integrity/review", json=review).status_code == 200


def events(c, name):
    with c.app_.state.db.tx() as cur:
        cur.execute("SELECT props, summary, actor FROM events WHERE name=%s ORDER BY id", (name,))
        return cur.fetchall()


def mail(c):
    return c.app_.state.ports.mail


def test_tenant_lists_reviewers(hcm, sa):
    t = hcm.get("/api/tenant").json()
    assert [r["audience"] for r in t["guest"]["reviewers"]] == ["Branch Manager", "Risk Committee"]
    assert t["hire_steps"]["required_reviewers"] == [r["audience"] for r in t["guest"]["reviewers"]]
    assert all(r["email"].endswith(".example") for r in t["guest"]["reviewers"]) and "mail_mock" in t["adapters"]
    s = sa.get("/api/tenant").json()
    assert [r["audience"] for r in s["guest"]["reviewers"]] == ["Client lead"] and s["guest"]["reviewers"][0]["email"].endswith(".example")
    assert "northwind" not in json.dumps(s).lower()  # the client behind a pod never leaves the server


def test_one_send_makes_a_link_per_reviewer_and_delivers(hcm):
    as_role(hcm, "recruiter")
    sl, rows = shortlist(hcm, "cb-ccm", 2)
    n_sent = len(events(hcm, "guest.link_sent"))
    r = hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [BM, RC]}, headers={"origin": "https://demo.test", "host": "demo.test"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert [l["audience"] for l in out["links"]] == ["Branch Manager", "Risk Committee"]
    assert [l["email"] for l in out["links"]] == [BM["email"], RC["email"]]
    assert all(l["token"] and l["url"] == f"/g/{l['token']}" and l["status"] == "active" for l in out["links"])
    assert all(l["delivery"]["status"] == "sent" and l["delivery"]["at"] for l in out["links"])
    assert out["notices"] == [] and out["check"]["status"] in ("passed", "unavailable")
    assert [s["status"] for s in out["submittals"]] == ["SUBMITTED", "SUBMITTED"] and {s["cv_id"] for s in out["submittals"]} == {r_["cv_id"] for r_ in rows}
    # the mock mail port recorded both messages, with the reviewer's own link; nothing left the process
    got = {m["audience"]: m for m in mail(hcm).sent[-2:]}
    assert got["Risk Committee"]["to"] == RC["email"] and got["Risk Committee"]["url"] == "https://demo.test" + out["links"][1]["url"]
    pub = hcm.get("/mock/mail/messages").json()
    assert len(pub) >= 2 and all("url" not in m and "body" not in m for m in pub)
    assert out["links"][0]["token"] not in json.dumps(pub)
    # the key does not stay in the outbox once delivered
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT status, payload FROM outbox WHERE kind='review_link' ORDER BY id DESC LIMIT 2")
        ob = cur.fetchall()
    assert all(o["status"] == "sent" and "url" not in o["payload"] and "body" not in o["payload"] for o in ob)
    # one send = one guest.link_sent (the shortlists-sent count), one link.delivered per reviewer, no address in any event
    sent = events(hcm, "guest.link_sent")
    assert len(sent) == n_sent + 1 and sent[-1]["props"]["link_ids"] == [l["id"] for l in out["links"]]
    dl = events(hcm, "link.delivered")[-2:]
    assert [d["props"]["audience"] for d in dl] == ["Branch Manager", "Risk Committee"] and "delivered to Risk Committee" in dl[1]["summary"]
    assert "@" not in json.dumps([e["props"] for e in dl + sent[-1:]])
    assert any(e["summary"].startswith("Mail delivered: review link sent") for e in events(hcm, "outbox.sent"))
    # later reads never show the key again
    v = hcm.get(f"/api/shortlists/{sl['id']}").json()
    assert all(l["token"] is None and l["url"] is None and l["delivery"]["status"] == "sent" for l in v["links"])
    assert [l["audience"] for l in v["links"]] == ["Branch Manager", "Risk Committee"] and v["sent_at"] and v["job_title"]


def test_two_reviewers_do_not_overwrite_each_other(hcm):
    as_role(hcm, "recruiter")
    sl, rows = shortlist(hcm, "cb-ccm", 2, skip=2)
    bm, rc = hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [BM, RC]}).json()["links"]
    g = hcm.get(f"/api/guest/{rc['token']}").json()
    assert g["audience"] == "Risk Committee" and "email" not in g and "@carbonbank" not in json.dumps(g)
    assert all(r_["display_name"].lower() not in json.dumps(g, ensure_ascii=False).lower() for r_ in rows)  # blind link: no real name
    ref1, ref2 = [p["ref"] for p in g["profiles"]]
    n0 = len(events(hcm, "decision.logged"))
    assert hcm.post(f"/api/guest/{bm['token']}/answer", json={"ref": ref1, "action": "Approve Candidate"}).status_code == 200
    v = hcm.get(f"/api/shortlists/{sl['id']}").json()
    it = v["items"][0]
    assert it["alias"] == ref1 and it["display_name"] == rows[0]["display_name"]
    assert [(d["audience"], d["action"]) for d in it["decisions"]] == [("Branch Manager", "Approve Candidate"), ("Risk Committee", None)]
    assert it["decided"] is False and v["decided_count"] == 0 and len(events(hcm, "decision.logged")) == n0
    why = "Exposure limit breached on two existing facilities"
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref1, "action": "Decline", "reason": why}).status_code == 200
    v = hcm.get(f"/api/shortlists/{sl['id']}").json()
    d = v["items"][0]["decisions"]
    assert [(x["audience"], x["link_id"], x["action"], x["reason"]) for x in d] == [
        ("Branch Manager", bm["id"], "Approve Candidate", ""), ("Risk Committee", rc["id"], "Decline", why)]
    assert all(x["at"] and x["link_status"] == "active" for x in d)
    assert v["items"][0]["decided"] is True and v["items"][1]["decided"] is False and v["decided_count"] == 1
    assert all(x["action"] is None for x in v["items"][1]["decisions"]) and len(v["items"][1]["decisions"]) == 2
    log = events(hcm, "decision.logged")
    assert len(log) == n0 + 1 and log[-1]["props"]["ref"] == ref1 and log[-1]["props"]["reviewers"] == 2
    as_role(hcm, "fde")
    assert hcm.get("/api/inspector/metrics").json()["time_to_decision_s"] >= 0
    as_role(hcm, "recruiter")
    assert "2 of 2 reviewers answered" in log[-1]["summary"] and why not in json.dumps(log[-1]["props"])  # reasons are for staff only
    # a revised answer is the reviewer's latest; the decision is logged once
    assert hcm.post(f"/api/guest/{bm['token']}/answer", json={"ref": ref1, "action": "Request Changes / Hold", "reason": "wait", "revise": True}).status_code == 200
    v = hcm.get(f"/api/shortlists/{sl['id']}").json()
    assert v["items"][0]["decisions"][0]["action"] == "Request Changes / Hold" and len(events(hcm, "decision.logged")) == n0 + 1
    # Revoking access cannot remove a required role. An earlier answer stays in the log.
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref2, "action": "Approve Candidate"}).status_code == 200
    rv = hcm.post(f"/api/links/{bm['id']}/revoke").json()
    assert rv["status"] == "revoked" and rv["audience"] == "Branch Manager" and rv["token"] is None
    v = hcm.get(f"/api/shortlists/{sl['id']}").json()
    it2 = v["items"][1]
    assert it2["waiting"] == ["Branch Manager"] and not it2["decided"]
    assert it2["decisions"][0]["link_status"] == "revoked" and it2["decisions"][0]["action"] is None
    blocked = hcm.post(f"/api/submittals/{it2['submittal_id']}/status", json={"status": "INTERVIEW_FINAL", **IV})
    assert blocked.status_code == 409 and blocked.json()["waiting"] == ["Branch Manager"]
    assert [x["link_status"] for x in v["items"][0]["decisions"]] == ["revoked", "active"]  # an answer given before the revoke stays in the log
    # the list page
    ls = hcm.get("/api/shortlists").json()
    me = next(x for x in ls if x["id"] == sl["id"])
    assert me["job_id"] == "cb-ccm" and me["job_title"] and me["n_items"] == 2 and me["answered"] == 2 and me["decided"] == 1 and me["placed"] == 0
    assert {r_["audience"]: r_["answered"] for r_ in me["reviewers"]} == {"Branch Manager": 1, "Risk Committee": 2}
    assert len(me["links"]) == 2 and all(l["token"] is None for l in me["links"])
    assert ls == sorted(ls, key=lambda x: -x["id"])


def test_unsent_shortlists_are_listed_only_when_asked(hcm):
    as_role(hcm, "recruiter")
    sl, _ = shortlist(hcm, "cb-ccm", 1, skip=8)  # a person no earlier test has sent: a submittal belongs to (person, job), not to a shortlist
    assert sl["id"] not in [x["id"] for x in hcm.get("/api/shortlists").json()]
    row = next(x for x in hcm.get("/api/shortlists?all=1").json() if x["id"] == sl["id"])
    assert row["sent_at"] is None and row["links"] == [] and row["reviewers"] == []
    v = hcm.get(f"/api/shortlists/{sl['id']}").json()
    assert v["sent_at"] is None and v["items"][0]["decisions"] == [] and v["items"][0]["decided"] is False
    assert v["items"][0]["submittal_id"] is None and v["items"][0]["status"] is None and v["items"][0]["next_status"] is None


def test_old_single_link_reply_and_bad_recipients(hcm):
    as_role(hcm, "recruiter")
    sl, _ = shortlist(hcm, "cb-ccm", 1, skip=4)
    n_mail = len(mail(hcm).sent)
    for bad in ([], [{"audience": "Risk Committee", "email": "not-an-address"}], [{"audience": "", "email": "a@b.example"}], [RC, RC],
                [{"audience": f"R{i}", "email": "a@b.example"} for i in range(7)], "x"):
        r = hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": bad})
        assert r.status_code == 400 and r.json()["detail"], bad
    assert hcm.get(f"/api/shortlists/{sl['id']}").json()["links"] == [] and len(mail(hcm).sent) == n_mail
    old = hcm.post(f"/api/shortlists/{sl['id']}/links", json=OK).json()
    assert old["token"] and old["url"] == f"/g/{old['token']}" and old["status"] == "active" and "links" not in old
    assert old["audience"] is None and old["email"] is None and old["delivery"] == {"status": "none", "at": None}
    assert old["notices"] == [] and len(old["submittals"]) == 1 and len(mail(hcm).sent) == n_mail
    assert hcm.get(f"/api/guest/{old['token']}").json()["audience"] is None
    ref = hcm.get(f"/api/guest/{old['token']}").json()["profiles"][0]["ref"]  # the person's number on this job, not their shortlist position
    assert ref != "Candidate #01" and hcm.post(f"/api/guest/{old['token']}/answer", json={"ref": ref, "action": "Approve Candidate"}).status_code == 200
    it = hcm.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
    assert not it["decided"] and it["waiting"] == ["Branch Manager", "Risk Committee"]
    assert all(d["link_status"] == "missing" for d in it["decisions"])
    blocked = hcm.post(f"/api/submittals/{it['submittal_id']}/status", json={"status": "INTERVIEW_FINAL", **IV})
    assert blocked.status_code == 409 and blocked.json()["waiting"] == it["waiting"]
    assert it["answer"]["action"] == "Approve Candidate"  # the old field is still there
    as_role(hcm, "viewer")
    assert hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [BM]}).status_code == 403
    assert hcm.get("/api/shortlists").status_code == 200
    as_role(hcm, "recruiter")


def test_gates_run_once_before_any_link(hcm):
    as_role(hcm, "recruiter")
    sl, rows = shortlist(hcm, "cb-ccm", 2, skip=5)
    cv = rows[0]["cv_id"]
    with hcm.app_.state.db.tx(None) as cur:  # make one CV keyword-only: the confirm gate must stop the whole send
        cur.execute("SELECT extraction FROM cv_documents WHERE id=%s", (cv,))
        saved = cur.fetchone()["extraction"]
        cur.execute("UPDATE cv_documents SET extraction = jsonb_set(extraction, '{screened_by}', '\"rules_only\"') WHERE id=%s", (cv,))
    try:
        n_mail = len(mail(hcm).sent)
        r = hcm.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_unchecked": True, "recipients": [BM, RC]})
        if r.status_code == 409 and r.json().get("needs_review"):  # the keyword cap made it a review case: also a gate, also no link
            assert hcm.get(f"/api/shortlists/{sl['id']}").json()["links"] == [] and len(mail(hcm).sent) == n_mail
            return
        assert r.status_code == 409 and r.json()["needs_confirm"] is True and r.json()["keyword_only_count"] == 1
        assert hcm.get(f"/api/shortlists/{sl['id']}").json()["links"] == [] and len(mail(hcm).sent) == n_mail
        n_kw = len(events(hcm, "shortlist.keyword_confirm"))
        out = hcm.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_unchecked": True, "confirm_keyword_only": True,
                                                                   "recipients": [BM, RC]}).json()
        assert len(out["links"]) == 2 and out["keyword_only_count"] == 1
        assert len(events(hcm, "shortlist.keyword_confirm")) == n_kw + 1  # once per call, not once per reviewer
        g = hcm.get(f"/api/guest/{out['links'][1]['token']}").json()
        assert g["disclosure"]["keyword_only_count"] == 1
    finally:
        with hcm.app_.state.db.tx(None) as cur:
            cur.execute("UPDATE cv_documents SET extraction=%s WHERE id=%s", (json.dumps(saved), cv))


def test_mail_failure_stays_on_the_outbox_and_retries(hcm):
    as_role(hcm, "recruiter")
    sl, _ = shortlist(hcm, "cb-teller", 1)
    n = len(events(hcm, "link.delivered"))
    mail(hcm).fail = True
    try:
        out = hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [BM]}).json()
    finally:
        mail(hcm).fail = False
    assert out["links"][0]["delivery"] == {"status": "queued", "at": None} and len(events(hcm, "link.delivered")) == n
    assert hcm.get(f"/api/shortlists/{sl['id']}").json()["links"][0]["delivery"]["status"] == "queued"
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE outbox SET next_at=now() WHERE kind='review_link' AND status='pending'")
    asyncio.run(hcm.app_.state.outbox.run_once())
    assert hcm.get(f"/api/shortlists/{sl['id']}").json()["links"][0]["delivery"]["status"] == "sent"
    assert len(events(hcm, "link.delivered")) == n + 1 and mail(hcm).sent[-1]["to"] == BM["email"]


def test_next_step_and_payroll_hold(hcm):
    as_role(hcm, "recruiter")
    sl, _ = shortlist(hcm, "cb-teller", 1, skip=1)
    out = hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [BM, RC]}).json()
    sub = out["submittals"][0]
    made = [e for e in events(hcm, "submittal.moved") if e["props"]["submittal_id"] == sub["submittal_id"]]
    assert len(made) == 1 and made[0]["props"]["from"] is None and made[0]["props"]["to"] == "SUBMITTED" and "submitted for" in made[0]["summary"]
    it = hcm.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
    assert (it["submittal_id"], it["status"], it["next_status"], it["sync"]) == (sub["submittal_id"], "SUBMITTED", "INTERVIEW_FINAL", None)
    # a second send of the same shortlist does not submit the person twice
    again = hcm.post(f"/api/shortlists/{sl['id']}/links", json=OK).json()
    assert again["submittals"][0]["submittal_id"] == sub["submittal_id"]
    go = lambda st, **kw: hcm.post(f"/api/submittals/{sub['submittal_id']}/status", json={"status": st, **kw})
    w = go("INTERVIEW_FINAL", **IV)  # nobody answered yet: the API refuses, and says who it waits for
    assert w.status_code == 409 and w.json()["reason"] == "not_approved" and w.json()["waiting"] == ["Branch Manager", "Risk Committee"]
    approve(hcm, [l["token"] for l in out["links"]], it["ref"])
    r = go("INTERVIEW_FINAL", **IV).json()
    assert r == {"id": sub["submittal_id"], "status": "INTERVIEW_FINAL", "global_lock_status": "SOFT_LOCKED", "next_status": "OFFER_ACCEPTED",
                 "moved": True, "sync": None, "interview": {"at": r["interview"]["at"], "place": "Branch 3, room 2"}, "offer": None}
    assert datetime.fromisoformat(r["interview"]["at"]) == datetime.fromisoformat(IV["interview"]["at"])
    assert go("INTERVIEW_FINAL").json()["moved"] is False and go("SUBMITTED").status_code == 409
    assert go("OFFER_ACCEPTED", offer={"amount": 30_000_000}).json()["next_status"] == "PLACED"
    moved = [e for e in events(hcm, "submittal.moved") if e["props"]["submittal_id"] == sub["submittal_id"]]
    assert [(e["props"]["from"], e["props"]["to"]) for e in moved] == [(None, "SUBMITTED"), ("SUBMITTED", "INTERVIEW_FINAL"), ("INTERVIEW_FINAL", "OFFER_ACCEPTED")]
    assert "from Interview to Offer accepted" in moved[-1]["summary"] and moved[-1]["actor"] == "recruiter"
    # placed while payroll is locked: the hire event is held, and says so
    as_role(hcm, "fde")
    assert hcm.post("/mock/vn-paysync/lock", json={"locked": True}).json()["locked"] is True
    as_role(hcm, "recruiter")
    try:
        p = go("PLACED").json()
        assert p["status"] == "PLACED" and p["next_status"] is None and p["sync"]["state"] == "held" and p["sync"]["window_hours"] == 48
        asyncio.run(hcm.app_.state.outbox.run_once())  # 423 from the payroll mock: retry
        it = hcm.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
        assert it["status"] == "PLACED" and it["next_status"] is None and it["sync"]["state"] == "held" and it["sync"]["attempts"] == 1
    finally:
        as_role(hcm, "fde")
        hcm.post("/mock/vn-paysync/lock", json={"locked": False})
        as_role(hcm, "recruiter")
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE outbox SET next_at=now() WHERE kind='placement' AND status='pending'")
    asyncio.run(hcm.app_.state.outbox.run_once())
    it = hcm.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
    assert it["sync"]["state"] == "sent" and it["sync"]["attempts"] == 2
    assert next(x for x in hcm.get("/api/shortlists").json() if x["id"] == sl["id"])["placed"] == 1
    assert go("WITHDRAWN").status_code == 409  # placed is final


def test_position_and_ingest_facts(hcm, sa):
    as_role(hcm, "recruiter")
    j = hcm.get("/api/jobs/cb-ccm").json()
    assert j["position"] == {"id": "cb-ccm", "free": 1, "slots": 1}
    rows = hcm.get("/api/jobs/cb-ccm/ranked").json()["rows"]
    assert all(isinstance(r["ingest"], str) and set(r["ingest_facts"]) == {"pages_parsed", "pages_total", "chars", "status"} for r in rows)
    assert all(r["ingest_facts"]["status"] == r["ingest"] and r["ingest_facts"]["pages_parsed"] <= r["ingest_facts"]["pages_total"] for r in rows)
    good = next(r for r in rows if r["ingest"] == "complete")
    assert good["ingest_facts"]["pages_total"] >= 1 and good["ingest_facts"]["pages_parsed"] >= 1 and good["ingest_facts"]["chars"] > 100
    ev = hcm.get(f"/api/cvs/{good['cv_id']}?job_id=cb-ccm").json()
    assert ev["ingest_facts"] == good["ingest_facts"] and ev["ingest"] == "complete"
    for r in rows + hcm.get("/api/jobs/cb-teller/ranked").json()["rows"]:  # a scan gave no text: no page parsed
        if r["ingest"] == "needs_ocr":
            assert r["ingest_facts"]["chars"] < 100 and r["ingest_facts"]["status"] == "needs_ocr"
    as_role(sa, "recruiter")
    assert "position" not in sa.get("/api/jobs/si-java").json()  # no position-budget adapter on this deployment
    rows = sa.get("/api/jobs/si-java/ranked?include_bench=1").json()["rows"]
    bench = [r for r in rows if r["source_type"] == "internal_bench"]
    assert bench and all(r["bench_rolloff_date"] in ("2026-12-28", "2027-01-10", "2027-01-20") for r in bench)
    assert all("bench_rolloff_date" not in r for r in rows if r["source_type"] != "internal_bench")
    # agency-owned CVs carry the agency and the day its ownership ends (shown on the HCM deployment's seed)
    # (the seed's agency CVs arrive with the demo batch, not with the preloads)
    as_role(hcm, "recruiter")
    wait_run(hcm, hcm.post("/api/jobs/cb-ccm/demo-batch").json()["run_id"])
    owned = [r for r in hcm.get("/api/jobs/cb-ccm/ranked").json()["rows"] if r.get("owned_until")]
    assert owned and all(r["agency"] and len(r["owned_until"]) == 10 and r["source_type"] == "external_agency" for r in owned)


def test_single_reviewer_pod_flow(sa):
    as_role(sa, "recruiter")
    sl, _ = shortlist(sa, "si-java", 2)
    cl = {"audience": "Client lead", "email": "client.lead@client-pod.example"}
    out = sa.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [cl]}).json()
    assert len(out["links"]) == 1 and out["links"][0]["blind"] is True and out["links"][0]["delivery"]["status"] == "sent" and out["notices"] == []
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT pod_id, status FROM submittals WHERE id = ANY(%s)", ([s["submittal_id"] for s in out["submittals"]],))
        assert cur.fetchall() == [{"pod_id": "pod-us", "status": "SUBMITTED"}] * 2
    tok = out["links"][0]["token"]
    g = sa.get(f"/api/guest/{tok}").json()
    assert g["audience"] == "Client lead" and all("display_name" not in p for p in g["profiles"])
    n = len(events(sa, "decision.logged"))
    assert sa.post(f"/api/guest/{tok}/answer", json={"ref": g["profiles"][0]["ref"], "action": "Request Interview"}).status_code == 200
    v = sa.get(f"/api/shortlists/{sl['id']}").json()
    assert v["items"][0]["decided"] is True and v["items"][1]["decided"] is False and len(events(sa, "decision.logged")) == n + 1
    assert "1 of 1 reviewer answered" in events(sa, "decision.logged")[-1]["summary"]
    r = sa.post(f"/api/submittals/{v['items'][0]['submittal_id']}/status", json={"status": "INTERVIEW_FINAL", **IV}).json()
    assert r["global_lock_status"] == "SOFT_LOCKED" and r["next_status"] == "OFFER_ACCEPTED" and r["sync"] is None
    # pod isolation: another pod's lead sees neither the shortlist nor its links
    sa.cookies.set("ats_pod", "pod-eu")
    as_role(sa, "pod_lead")
    try:
        assert sl["id"] not in [x["id"] for x in sa.get("/api/shortlists?all=1").json()]
        assert sa.get(f"/api/shortlists/{sl['id']}").status_code == 404
        assert sa.post(f"/api/links/{out['links'][0]['id']}/revoke").status_code == 404
    finally:
        sa.cookies.delete("ats_pod")
        as_role(sa, "recruiter")
    assert sl["id"] in [x["id"] for x in sa.get("/api/shortlists").json()]


def test_guest_extras_are_masked_and_job_counts(sa):
    """The reviewer page's extra fields (role, must-haves with their line, counts, CV lines, own answer) on a seeded blind link:
    no name, email, phone, link or employer. Then the jobs list counts who is decided and who is placed."""
    import re

    as_role(sa, "recruiter")
    rows = sa.get("/api/jobs/si-java/ranked?include_bench=1").json()["rows"]
    rows = [r for r in rows if not (r.get("lock") or {}).get("blocks")]  # a send with a person locked elsewhere is refused
    pick = list({r["cv_id"]: r for r in rows[:4] + [r for r in rows if r["source_type"] == "internal_bench"][:1]}.values())
    sl = sa.post("/api/shortlists", json={"job_id": "si-java", "cv_ids": [r["cv_id"] for r in pick]}).json()
    clear_flags(sa, sl)
    out = sa.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [{"audience": "Client lead", "email": "lead@client-pod.example"}]}).json()
    tok = out["links"][0]["token"]
    g = sa.get(f"/api/guest/{tok}").json()
    live = [p for p in g["profiles"] if not p.get("held")]
    assert len(live) >= 3 and g["audience"] == "Client lead"
    for p in live:
        assert {"role", "must_haves", "facts", "cv_lines", "ingest", "ingest_pages", "ingest_pages_total", "ingest_chars", "masked_count", "answer"} <= set(p)
        assert p["answer"] is None and p["residual_pii_scan"] == "PASS" and "display_name" not in p and "codility" not in p and "english" not in p
        assert p["must_haves"] and all(m["verdict"] in ("met", "partial", "missing") and m["text"] for m in p["must_haves"])
        ids = {ln["id"] for ln in p["cv_lines"]}
        assert all((m["line_id"] in ids and m["quote"]) or (m["line_id"] is None and m["quote"] is None) for m in p["must_haves"])
        assert p.get("availability") in (None, "available", "bench") and p["ingest_pages"] <= p["ingest_pages_total"]
    assert any(p["cv_lines"] and p["facts"].get("skills") and any(m["quote"] for m in p["must_haves"]) for p in live)
    assert any(p.get("availability") == "bench" for p in live) and any(p["role"] for p in live)
    keys = ("role", "must_haves", "facts", "cv_lines", "answer")
    extras = json.dumps([{k: p.get(k) for k in keys} for p in g["profiles"]], ensure_ascii=False)
    low = extras.lower()
    assert len(g["profiles"]) == len(pick)
    for r, p in zip(pick, g["profiles"], strict=True):  # no name: the person's own name tokens are nowhere in their own extras
        own = json.dumps({k: p.get(k) for k in keys}, ensure_ascii=False).lower()
        assert r["display_name"].lower() not in low
        for part in r["display_name"].split():
            if len(part) >= 3:
                assert not re.search(rf"(?<!\w){re.escape(part.lower())}(?!\w)", own), part
    assert "@" not in extras and "+84" not in extras and not re.search(r"https?://|www\.|linkedin|github\.com", low)  # no email, phone, link
    assert not re.search(r"\+?\d[\d ().-]{8,}\d", "\n".join(ln["text"] for p in live for ln in p["cv_lines"]).replace("[REDACTED]", ""))
    for employer in sa.app_.state.tenant.employer_aliases:  # no past employer, only its alias
        assert employer.lower() not in low
    with sa.app_.state.db.tx(None) as cur:  # nothing the masker saw as an organisation in these CVs
        cur.execute("SELECT raw_text FROM cv_lines WHERE cv_id = ANY(%s) AND zone <> ''", ([r["cv_id"] for r in pick],))
        header = [x["raw_text"] for x in cur.fetchall() if len(x["raw_text"]) > 12]
    assert not any(h.lower() in low for h in header)  # header and footer zones (name, contact block) never reach the page
    # the reviewer's own answer comes back on that link only
    fresh = [i for i in sa.get(f"/api/shortlists/{sl['id']}").json()["items"] if i["status"] == "SUBMITTED" and not i["held"]]
    # Sending starts a new review and supersedes any older answers. Measure the change from this review.
    before = next(j for j in sa.get("/api/jobs").json() if j["id"] == "si-java")
    assert {"decided", "placed"} <= set(before)
    ref = fresh[0]["ref"]  # someone whose submittal no earlier test has moved
    assert sa.post(f"/api/guest/{tok}/answer", json={"ref": ref, "action": "Request Interview"}).status_code == 200
    again = {p["ref"]: p for p in sa.get(f"/api/guest/{tok}").json()["profiles"]}
    assert again[ref]["answer"]["action"] == "Request Interview" and again[ref]["answer"]["at"]
    # jobs list: one person decided and waiting for the next step; once moved, no longer waiting; placed counts
    now = next(j for j in sa.get("/api/jobs").json() if j["id"] == "si-java")
    assert now["decided"] == before["decided"] + 1 and now["placed"] == before["placed"]
    sub_id = fresh[0]["submittal_id"]
    for st, step in (("INTERVIEW_FINAL", IV), ("OFFER_ACCEPTED", START), ("PLACED", {})):
        assert sa.post(f"/api/submittals/{sub_id}/status", json={"status": st, **step}).status_code == 200
    end = next(j for j in sa.get("/api/jobs").json() if j["id"] == "si-java")
    assert end["decided"] == before["decided"] and end["placed"] == before["placed"] + 1
    # a dead link says why, and who to ask
    sa.post(f"/api/links/{out['links'][0]['id']}/revoke")
    gone = sa.get(f"/api/guest/{tok}")
    assert gone.status_code == 410 and gone.json()["detail"]["status"] == "revoked" and gone.json()["detail"]["sender_role"] == "recruiter"
    assert {"status", "at", "sender_unit", "sender_role"} <= set(gone.json()["detail"])


def test_reset_clears_the_flow(hcm):
    as_role(hcm, "fde")
    assert hcm.post("/api/admin/reset?wait=1").status_code == 200
    # only the seeded desk is back (2 shortlists, 4 links, 5 submittals), and it sent no mail
    assert sorted(s["job_id"] for s in hcm.get("/api/shortlists?all=1").json()) == ["cb-ccm", "cb-teller"] and mail(hcm).sent == []
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("SELECT (SELECT count(*) FROM submittals) AS s, (SELECT count(*) FROM guest_links) AS l, (SELECT count(*) FROM outbox) AS o")
        assert cur.fetchone() == {"s": 5, "l": 4, "o": 0}
    clear_desk(hcm)
