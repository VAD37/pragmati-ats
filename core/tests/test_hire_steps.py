# ruff: noqa: F811
"""Hire steps (core/ats_core/steps.py): the API keeps the order, the interview and the offer carry data, the salary-edit freeze
reopens Risk's approval, the amount is masked, Silico has no amount, and a reviewer's hold can be asked again."""
import csv
import io
import json
from datetime import datetime

import pytest
from conftest import as_role, hcm, sa  # noqa: F401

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
    for why in sl["check"]["reasons"] if sl["check"]["status"] == "failed" else []:
        c.post(f"/api/cvs/{why['cv_id']}/integrity/review", json={"decision": "cleared", "note": "checked by hand"})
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
    top = {"amount": 46_000_000, "currency": "VND"}  # the port's own limit (band + its tolerance), never computed in core
    assert over.status_code == 409 and over.json() == {"detail": "the offer is above the position budget", "reason": "over_budget", "max": top}
    assert hcm.get(f"/api/shortlists/{sid}").json()["offer_max"] == top
    assert hcm.app_.state.ports.budget.check("cb-ccm")["max_offer"] == top["amount"]
    assert move(hcm, sub, "OFFER_ACCEPTED", offer={"amount": top["amount"] + 1}).json()["reason"] == "over_budget"  # one above the max: refused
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
    assert next(d for d in it["decisions"] if d["audience"] == "Branch Manager")["action"] == APPROVE  # only Risk reopens
    p = move(hcm, sub, "PLACED")
    assert p.status_code == 409 and p.json()["frozen"] and p.json()["waiting"] == ["Risk Committee"] and "offer changed" in p.json()["detail"]
    # the reviewer's page reads the same rule: the old approval is pending again, with the reason and no amount
    g = hcm.get(f"/api/guest/{tok['Risk Committee']}").json()
    mine = next(p for p in g["profiles"] if p["ref"] == ref)
    assert mine["answer"] is None and mine["reopened"] == {"kind": "offer_changed"}
    assert "44000000" not in json.dumps(g) and "44,000,000" not in json.dumps(g) and "44.000.000" not in json.dumps(g)
    bm_view = next(p for p in hcm.get(f"/api/guest/{tok['Branch Manager']}").json()["profiles"] if p["ref"] == ref)
    assert bm_view["answer"]["action"] == APPROVE and "reopened" not in bm_view  # only Risk reopens
    # Risk approves again on the same link, no `revise` needed: the freeze lifts
    r = hcm.post(f"/api/guest/{tok['Risk Committee']}/answer", json={"ref": ref, "action": APPROVE})
    assert r.status_code == 200 and r.json() == {"ok": True, "revised": False}
    assert next(p for p in hcm.get(f"/api/guest/{tok['Risk Committee']}").json()["profiles"] if p["ref"] == ref)["answer"]["action"] == APPROVE
    it = item(hcm, sid, ref)
    assert not it["frozen"] and it["waiting"] == []
    # masking: a role that may not see salary gets the fact, not the number
    as_role(hcm, "branch_manager")
    hidden = item(hcm, sid, ref)["offer"]
    assert hidden == {"start_date": "2027-01-04", "amount_hidden": True}
    assert hcm.get(f"/api/shortlists/{sid}").json()["offer_max"] is None  # no limit for a role that may not see amounts
    assert hcm.post(f"/api/submittals/{sub}/offer", json={"amount": 1}).status_code == 403
    as_role(hcm, "recruiter")
    # no amount in events, the CSV, mail or the guest page
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT props::text AS p, summary FROM events WHERE name IN ('submittal.moved', 'offer.changed', 'answer.reopened')")
        blob = json.dumps(cur.fetchall())
    assert "42000000" not in blob and "44000000" not in blob
    assert "44000000" not in hcm.get(f"/api/shortlists/{sid}/export?format=csv").text
    assert "44000000" not in hcm.get(f"/api/guest/{tok['Risk Committee']}").text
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
    # the reviewer's page: pending again, with the note (no name, no amount in it)
    mine = next(p for p in hcm.get(f"/api/guest/{tok['Risk Committee']}").json()["profiles"] if p["ref"] == ref)
    assert mine["answer"] is None and mine["reopened"] == {"kind": "ask_again", "note": "Loan book attached now"}
    # the reviewer answers again on the same link, without `revise`: counted
    answer(hcm, tok["Risk Committee"], ref, APPROVE)
    assert item(hcm, sid, ref)["waiting"] == [] and move(hcm, items[0]["submittal_id"], "INTERVIEW_FINAL", **IV).status_code == 200
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT props FROM events WHERE name='answer.reopened' ORDER BY id DESC LIMIT 1")
        p = cur.fetchone()["props"]
    assert p["kind"] == "ask_again" and "note" not in p


def test_ask_again_note_never_carries_name_or_amount(hcm):
    sid, items, tok = send(hcm, "cb-ccm", [RC], skip=3)
    ref, name = items[0]["ref"], items[0]["display_name"]
    answer(hcm, tok["Risk Committee"], ref, HOLD, "Need more")
    n_mail = len(hcm.app_.state.ports.mail.sent)
    note = f"{name} now at 45,000,000 VND, call 0912 345 678"
    assert hcm.post(f"/api/shortlists/{sid}/ask-again", json={"ref": ref, "audience": "Risk Committee", "note": note}).status_code == 200
    mine = next(p for p in hcm.get(f"/api/guest/{tok['Risk Committee']}").json()["profiles"] if p["ref"] == ref)
    sent = hcm.app_.state.ports.mail.sent[n_mail:]
    for text in (mine["reopened"]["note"], sent[0]["body"]):
        low = text.lower()
        assert all(t.lower() not in low for t in name.split() if len(t) >= 3), text
        assert "45,000,000" not in text and "0912" not in text and "[NAME]" in text
    # the recruiter still reads the note as typed (staff side)
    assert next(d for d in item(hcm, sid, ref)["decisions"] if d["audience"] == "Risk Committee")["reset"]["note"] == note


def test_silico_has_no_amount(sa):
    t = sa.get("/api/tenant").json()["hire_steps"]
    assert t == {"approve": "Request Interview", "hold": "Hold / Keep in Pool", "offer": {"field": "start_date"}}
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
    assert sa.get(f"/api/shortlists/{sid}").json()["offer_max"] is None  # no amount, no limit
