# ruff: noqa: F811
"""Hire steps (core/ats_core/steps.py): the API keeps the order, the interview and the offer carry data, the salary-edit freeze
reopens Risk's approval, the amount is masked, Silico has no amount, and a reviewer's hold can be asked again."""
import csv
import io
import json
from datetime import datetime

import pytest
from conftest import as_role, hcm, sa  # noqa: F401
from test_flow import clear_flags

OK = {"expiry_hours": 72, "blind": True, "confirm_keyword_only": True, "confirm_unchecked": True}
BM = {"audience": "Branch Manager", "email": "branch.manager@carbonbank.example"}
RC = {"audience": "Risk Committee", "email": "risk.committee@carbonbank.example"}
CL = {"audience": "Client lead", "email": "client.lead@client-pod.example"}
IV = {"interview": {"at": "2026-12-21T09:30:00+07:00", "place": "Room 2"}}
APPROVE, HOLD = "Approve Candidate", "Request Changes / Hold"


def _clear(c):
    with c.app_.state.db.tx(None) as cur:
        cur.execute("TRUNCATE submittals, guest_answers, guest_links, shortlist_items, shortlists RESTART IDENTITY CASCADE")


@pytest.fixture(autouse=True, scope="module")
def _fresh(hcm, sa):
    _clear(hcm)
    _clear(sa)


def send(c, job, recips, n=1, skip=0):
    """Shortlist n fresh people and send one link per reviewer. Returns (shortlist id, items, {audience: token})."""
    as_role(c, "recruiter")
    rows = [r for r in c.get(f"/api/jobs/{job}/ranked").json()["rows"] if not (r.get("lock") or {}).get("blocks")][skip:skip + n]
    sl = c.post("/api/shortlists", json={"job_id": job, "cv_ids": [r["cv_id"] for r in rows]}).json()
    clear_flags(c, sl)
    out = c.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": recips})
    assert out.status_code == 200, out.text
    items = c.get(f"/api/shortlists/{sl['id']}").json()["items"]
    return sl["id"], items, {l["audience"]: l["token"] for l in out.json()["links"]}


def at(v):
    return datetime.fromisoformat(v)


T = at(IV["interview"]["at"])


def answer(c, token, ref, action, reason="", revise=False):
    r = c.post(f"/api/guest/{token}/answer", json={"ref": ref, "action": action, "reason": reason, **({"revise": True} if revise else {})})
    assert r.status_code == 200, r.text


def move(c, sub, status, **kw):
    return c.post(f"/api/submittals/{sub}/status", json={"status": status, **kw})


def item(c, sid, ref):
    return next(i for i in c.get(f"/api/shortlists/{sid}").json()["items"] if i["ref"] == ref)


def test_order_is_kept_by_the_api(hcm):
    sid, items, tok = send(hcm, "cb-ccm", [BM, RC])
    it = items[0]
    sub, ref = it["submittal_id"], it["ref"]
    assert it["waiting"] == ["Branch Manager", "Risk Committee"] and it["frozen"] is False and it["interview"] is None
    r = move(hcm, sub, "INTERVIEW_FINAL", **IV)
    assert r.status_code == 409 and r.json() == {"detail": "waiting for Branch Manager, Risk Committee", "reason": "not_approved",
                                                 "waiting": ["Branch Manager", "Risk Committee"], "answers": [], "frozen": False}
    answer(hcm, tok["Risk Committee"], ref, APPROVE)
    r = move(hcm, sub, "INTERVIEW_FINAL", **IV)
    assert r.status_code == 409 and r.json()["waiting"] == ["Branch Manager"]
    assert item(hcm, sid, ref)["waiting"] == ["Branch Manager"]
    answer(hcm, tok["Branch Manager"], ref, HOLD, "Ask for the loan book")
    r = move(hcm, sub, "INTERVIEW_FINAL", **IV)
    assert r.status_code == 409 and r.json()["detail"] == f"Branch Manager answered {HOLD}" and r.json()["waiting"] == []
    answer(hcm, tok["Branch Manager"], ref, APPROVE, revise=True)
    assert move(hcm, sub, "OFFER_ACCEPTED", offer={"amount": 30_000_000}).status_code == 409  # one step at a time
    assert move(hcm, sub, "INTERVIEW_FINAL").status_code == 400  # the interview needs a time
    assert move(hcm, sub, "INTERVIEW_FINAL", interview={"at": "2026-12-21T09:30"}).status_code == 400  # with a zone
    r = move(hcm, sub, "INTERVIEW_FINAL", **IV)
    assert r.status_code == 200 and r.json()["interview"]["place"] == "Room 2"
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT props FROM events WHERE name='submittal.moved' AND props->>'submittal_id'=%s ORDER BY id DESC LIMIT 1", (str(sub),))
        assert at(cur.fetchone()["props"]["interview_at"]) == T
    it = item(hcm, sid, ref)
    assert it["status"] == "INTERVIEW_FINAL" and at(it["interview"]["at"]) == T and it["waiting"] == []
    csv_rows = list(csv.DictReader(io.StringIO(hcm.get(f"/api/shortlists/{sid}/export?format=csv").text)))
    assert all(at(r_["interview_at"]) == T for r_ in csv_rows if r_["person"] == ref)
    # leaving the flow stays open from any state, approvals or not
    assert move(hcm, sub, "REJECTED", reason="client chose another").status_code == 200


def test_salary_relock_and_masking(hcm):
    sid, items, tok = send(hcm, "cb-ccm", [BM, RC], skip=1)
    sub, ref = items[0]["submittal_id"], items[0]["ref"]
    for aud in ("Branch Manager", "Risk Committee"):
        answer(hcm, tok[aud], ref, APPROVE)
    assert move(hcm, sub, "INTERVIEW_FINAL", **IV).status_code == 200
    assert move(hcm, sub, "OFFER_ACCEPTED", offer={"start_date": "2027-01-04"}).status_code == 400  # Carbon's offer takes an amount
    over = move(hcm, sub, "OFFER_ACCEPTED", offer={"amount": 99_000_000})  # default band 40M VND, 15% cap: blocked by the budget port
    assert over.status_code == 409 and over.json() == {"detail": "the offer is above the position budget", "reason": "over_budget"}
    r = move(hcm, sub, "OFFER_ACCEPTED", offer={"amount": 42_000_000, "start_date": "2027-01-04"})
    assert r.status_code == 200 and r.json()["offer"] == {"start_date": "2027-01-04", "amount": 42_000_000, "currency": "VND", "period": "month"}
    # same amount again: nothing reopens
    same = hcm.post(f"/api/submittals/{sub}/offer", json={"amount": 42_000_000}).json()
    assert same["changed"] is False and same["frozen"] is False
    assert hcm.post(f"/api/submittals/{sub}/offer", json={"amount": 99_000_000}).json()["reason"] == "over_budget"
    n_mail = len(hcm.app_.state.ports.mail.sent)
    ed = hcm.post(f"/api/submittals/{sub}/offer", json={"amount": 44_000_000})
    assert ed.status_code == 200, ed.text
    assert ed.json()["changed"] and ed.json()["relocked"] == "Risk Committee" and ed.json()["frozen"] and ed.json()["waiting"] == ["Risk Committee"]
    mails = hcm.app_.state.ports.mail.sent[n_mail:]
    assert len(mails) == 1 and mails[0]["audience"] == "Risk Committee" and "44" not in mails[0]["body"] and "42" not in mails[0]["subject"]
    it = item(hcm, sid, ref)
    risk = next(d for d in it["decisions"] if d["audience"] == "Risk Committee")
    assert it["frozen"] and risk["action"] is None and risk["reset"]["kind"] == "offer_changed"
    def guest_profile(role):
        return hcm.get(f"/api/guest/{tok[role]}").json()["profiles"][0]
    assert guest_profile("Risk Committee")["answer"] is None
    assert guest_profile("Risk Committee")["reset"] == {"kind": "offer_changed"}
    assert guest_profile("Branch Manager")["answer"]["action"] == APPROVE
    assert next(d for d in it["decisions"] if d["audience"] == "Branch Manager")["action"] == APPROVE  # only Risk reopens
    p = move(hcm, sub, "PLACED")
    assert p.status_code == 409 and p.json()["frozen"] and p.json()["waiting"] == ["Risk Committee"] and "offer changed" in p.json()["detail"]
    # A replacement link carries the original answer timestamp. It cannot lift a freeze on its own.
    renewed = hcm.post(f"/api/links/{risk['link_id']}/reissue", json={}).json()
    assert item(hcm, sid, ref)["frozen"] and move(hcm, sub, "PLACED").status_code == 409
    tok["Risk Committee"] = renewed["token"]
    assert guest_profile("Risk Committee")["reset"] == {"kind": "offer_changed"}
    answer(hcm, tok["Risk Committee"], ref, APPROVE, revise=True)
    assert "reset" not in guest_profile("Risk Committee")
    it = item(hcm, sid, ref)
    assert not it["frozen"] and it["waiting"] == []
    # masking: a role that may not see salary gets the fact, not the number
    as_role(hcm, "branch_manager")
    hidden = item(hcm, sid, ref)["offer"]
    assert hidden == {"start_date": "2027-01-04", "amount_hidden": True}
    assert hcm.post(f"/api/submittals/{sub}/offer", json={"amount": 1}).status_code == 403
    as_role(hcm, "recruiter")
    # no amount in events, the CSV, mail or the guest page
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT props::text AS p, summary FROM events WHERE name IN ('submittal.moved', 'offer.changed', 'answer.reopened')")
        blob = json.dumps(cur.fetchall())
    assert "42000000" not in blob and "44000000" not in blob
    assert "44000000" not in hcm.get(f"/api/shortlists/{sid}/export?format=csv").text
    assert "44000000" not in hcm.get(f"/api/guest/{tok['Risk Committee']}").text
    # Editing again requires a new decision, even on the replacement link.
    assert hcm.post(f"/api/submittals/{sub}/offer", json={"amount": 43_000_000}).json()["frozen"]
    assert move(hcm, sub, "PLACED").status_code == 409
    answer(hcm, tok["Risk Committee"], ref, APPROVE, revise=True)
    assert move(hcm, sub, "PLACED").status_code == 200


def test_ask_again_after_a_hold(hcm):
    sid, items, tok = send(hcm, "cb-ccm", [BM, RC], skip=2)
    ref = items[0]["ref"]
    answer(hcm, tok["Branch Manager"], ref, APPROVE)
    ask = lambda aud, note="Loan book attached now": hcm.post(f"/api/shortlists/{sid}/ask-again", json={"ref": ref, "audience": aud, "note": note})
    assert ask("Branch Manager").status_code == 409  # an approval is not a hold
    assert ask("Risk Committee").status_code == 409  # nor is a pending answer
    answer(hcm, tok["Risk Committee"], ref, HOLD, "Ask for the 2024 loan book")
    assert ask("Risk Committee", " ").status_code == 400  # the note is needed
    n_mail = len(hcm.app_.state.ports.mail.sent)
    r = ask("Risk Committee")
    assert r.status_code == 200, r.text
    risk = next(d for d in r.json()["decisions"] if d["audience"] == "Risk Committee")
    assert risk["action"] is None and risk["reset"] == {"kind": "ask_again", "note": "Loan book attached now", "at": risk["reset"]["at"]}
    mail = hcm.app_.state.ports.mail.sent[n_mail:]
    assert len(mail) == 1 and mail[0]["audience"] == "Risk Committee" and "Loan book attached now" in mail[0]["body"]
    it = item(hcm, sid, ref)
    assert it["waiting"] == ["Risk Committee"] and not it["decided"]
    profile = hcm.get(f"/api/guest/{tok['Risk Committee']}").json()["profiles"][0]
    assert profile["answer"] is None and profile["reset"] == {"kind": "ask_again"}
    assert "Loan book attached now" not in json.dumps(profile)
    # the reviewer answers again on the same link: counted
    answer(hcm, tok["Risk Committee"], ref, APPROVE, revise=True)
    assert item(hcm, sid, ref)["waiting"] == [] and move(hcm, items[0]["submittal_id"], "INTERVIEW_FINAL", **IV).status_code == 200
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT props FROM events WHERE name='answer.reopened' ORDER BY id DESC LIMIT 1")
        p = cur.fetchone()["props"]
    assert p["kind"] == "ask_again" and "note" not in p


def test_silico_has_no_amount(sa):
    t = sa.get("/api/tenant").json()["hire_steps"]
    assert t == {"approve": "Request Interview", "hold": "Hold / Keep in Pool", "offer": {"field": "start_date"}, "reserve_on_interview": True}
    sid, items, tok = send(sa, "si-java", [CL])
    sub, ref = items[0]["submittal_id"], items[0]["ref"]
    assert move(sa, sub, "INTERVIEW_FINAL", **IV).json()["reason"] == "not_approved"
    answer(sa, tok["Client lead"], ref, "Request Interview")
    assert move(sa, sub, "INTERVIEW_FINAL", **IV).status_code == 200
    bad = move(sa, sub, "OFFER_ACCEPTED", offer={"amount": 5000, "start_date": "2027-01-04"})
    assert bad.status_code == 400 and "not an amount" in bad.json()["detail"]
    assert move(sa, sub, "OFFER_ACCEPTED", offer={}).status_code == 400  # a start date is needed
    r = move(sa, sub, "OFFER_ACCEPTED", offer={"start_date": "2027-01-04"})
    assert r.status_code == 200 and r.json()["offer"] == {"start_date": "2027-01-04"}
    assert sa.post(f"/api/submittals/{sub}/offer", json={"amount": 5000}).status_code == 404
    it = item(sa, sid, ref)
    assert it["offer"] == {"start_date": "2027-01-04"} and "amount" not in json.dumps(it["offer"])


def test_required_roles_on_partial_sends_expiry_and_reissue(hcm):
    sid, (it,), tok = send(hcm, "cb-teller", [BM])
    sub, ref = it["submittal_id"], it["ref"]
    path = f"/api/shortlists/{sid}/links"

    def candidate():
        return item(hcm, sid, ref)

    def job():
        return next(j for j in hcm.get("/api/jobs").json() if j["id"] == "cb-teller")

    def decisions():
        with hcm.app_.state.db.tx() as cur:
            cur.execute("SELECT props FROM events WHERE name='decision.logged' AND props->>'shortlist_id'=%s", (str(sid),))
            return [r["props"] for r in cur.fetchall()]

    answer(hcm, tok["Branch Manager"], ref, APPROVE)
    assert candidate()["waiting"] == ["Risk Committee"] and not candidate()["decided"]
    assert move(hcm, sub, "INTERVIEW_FINAL", **IV).json()["waiting"] == ["Risk Committee"]
    for recips in ([BM, {**RC, "email": BM["email"]}], [{**RC, "email": f" {BM['email'].upper()} "}], [{**RC, "audience": "Other"}]):
        assert hcm.post(path, json={**OK, "recipients": recips}).status_code == 400
    assert len(hcm.get(f"/api/shortlists/{sid}").json()["links"]) == 1
    rc = hcm.post(path, json={**OK, "recipients": [RC]}).json()["links"][0]
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET expires_at=now() - interval '1 minute' WHERE shortlist_id=%s", (sid,))
    assert candidate()["waiting"] == ["Risk Committee"] and candidate()["decisions"][1]["link_status"] == "expired"
    assert not decisions() and job()["decided"] == 0 and job()["awaiting"] == 1
    assert move(hcm, sub, "INTERVIEW_FINAL", **IV).status_code == 409
    fresh = hcm.post(f"/api/links/{rc['id']}/reissue", json={}).json()
    assert candidate()["waiting"] == ["Risk Committee"] and not decisions()
    answer(hcm, fresh["token"], ref, APPROVE)
    assert candidate()["decided"] and not candidate()["waiting"]
    assert job()["decided"] == 1 and job()["awaiting"] == 0 and job()["answered"] == 1
    event, = decisions()
    assert event["audiences"] == ["Branch Manager", "Risk Committee"] and event["link_ids"][1] == fresh["id"]
    assert "@" not in json.dumps(event)
    assert move(hcm, sub, "INTERVIEW_FINAL", **IV).status_code == 200
    answer(hcm, fresh["token"], ref, HOLD, "Awaiting documents", revise=True)
    assert move(hcm, sub, "OFFER_ACCEPTED", offer={"amount": 1000}).status_code == 409


def test_imported_offer_needs_required_reviews_before_placement(hcm):
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("INSERT INTO submittals (candidate_id, job_id, status) SELECT candidate_id, job_id, 'OFFER_ACCEPTED'"
                    " FROM cv_documents d WHERE d.job_id='cb-ccm' AND NOT EXISTS (SELECT 1 FROM submittals s"
                    " WHERE s.job_id=d.job_id AND s.candidate_id=d.candidate_id) LIMIT 1 RETURNING id")
        sub = cur.fetchone()["id"]
    blocked = move(hcm, sub, "PLACED")
    assert blocked.status_code == 409 and blocked.json()["waiting"] == ["Branch Manager", "Risk Committee"]
    assert move(hcm, sub, "WITHDRAWN", reason="Candidate withdrew").status_code == 200


def test_newest_sent_review_controls_even_when_drafts_were_created_in_reverse(hcm):
    as_role(hcm, "recruiter")
    row = hcm.get("/api/jobs/cb-ccm/ranked").json()["rows"][6]
    body = {"job_id": "cb-ccm", "cv_ids": [row["cv_id"]]}
    early, late = [hcm.post("/api/shortlists", json=body).json() for _ in range(2)]
    clear_flags(hcm, late)
    sent = hcm.post(f"/api/shortlists/{late['id']}/links", json={**OK, "recipients": [BM, RC]}).json()
    sub, ref = sent["submittals"][0]["submittal_id"], late["items"][0]["ref"]
    for link in sent["links"]:
        answer(hcm, link["token"], ref, APPROVE)
    assert item(hcm, late["id"], ref)["decided"]
    # An existing installation may contain duplicate destinations. Those old decisions must not advance a candidate.
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET email=%s WHERE shortlist_id=%s", (BM["email"], late["id"]))
        assert cur.rowcount == 2
    # A status change rechecks the database even when a previous GET of this shortlist is cached.
    assert move(hcm, sub, "INTERVIEW_FINAL", **IV).status_code == 409
    assert not item(hcm, late["id"], ref)["decided"]
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET email=%s WHERE id=%s", (RC["email"], sent["links"][1]["id"]))
    assert hcm.post(f"/api/shortlists/{early['id']}/links", json={**OK, "recipients": [BM]}).status_code == 200
    assert hcm.post(f"/api/links/{sent['links'][1]['id']}/reissue", json={}).status_code == 200
    blocked = move(hcm, sub, "INTERVIEW_FINAL", **IV)
    assert blocked.status_code == 409 and blocked.json()["waiting"] == ["Branch Manager", "Risk Committee"]
    historical = item(hcm, late["id"], ref)
    assert historical["decided"] and historical["next_status"] is None
    assert historical["current_review_id"] == early["id"]
    assert item(hcm, early["id"], ref)["next_status"] == "INTERVIEW_FINAL"
    order = [s["id"] for s in hcm.get("/api/shortlists").json()]
    assert order.index(early["id"]) < order.index(late["id"])
