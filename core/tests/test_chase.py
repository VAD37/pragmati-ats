# ruff: noqa: F811
"""Chasing a reviewer (remind, SLA facts on the link) and the decision trail as CSV."""
import csv
import io
import json

from conftest import as_role, hcm, sa  # noqa: F401
from test_flow import BM, OK, RC, events, mail, shortlist


def send(c, job, recips, n=2, skip=0):
    sl, rows = shortlist(c, job, n, skip=skip)
    return sl, rows, c.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": recips}).json()["links"]


def link_of(c, sid, lid):
    return next(l for l in c.get(f"/api/shortlists/{sid}").json()["links"] if l["id"] == lid)


def test_remind_sends_once_an_hour_and_shows_on_the_link(hcm):
    as_role(hcm, "recruiter")
    sl, _, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], skip=4)
    assert link_of(hcm, sl["id"], rc["id"])["sla"] == {"state": None, "reminded_at": None, "reminders": 0}
    n_mail, n_ev = len(mail(hcm).sent), len(events(hcm, "link.reminded"))
    r = hcm.post(f"/api/shortlists/{sl['id']}/links/{rc['id']}/remind")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["sla"]["state"] == "Auto-Reminder Sent" and out["sla"]["reminders"] == 1 and out["sla"]["reminded_at"]
    assert out["token"] is None and out["url"] is None
    # one more message through the mail port, to that reviewer, without the link (its key is stored as a hash only)
    m = mail(hcm).sent[-1]
    assert len(mail(hcm).sent) == n_mail + 1 and m["to"] == RC["email"] and m["subject"].startswith("Reminder: shortlist for review")
    assert m["url"] is None and "/g/" not in m["body"] and rc["token"] not in json.dumps(m)
    ev = events(hcm, "link.reminded")
    assert len(ev) == n_ev + 1 and ev[-1]["props"]["audience"] == "Risk Committee" and "@" not in json.dumps(ev[-1]["props"])
    assert "reminded Risk Committee" in ev[-1]["summary"]
    # the other reviewer is untouched; the shortlist payload carries the same facts
    assert link_of(hcm, sl["id"], bm["id"])["sla"]["state"] is None
    assert link_of(hcm, sl["id"], rc["id"])["sla"]["state"] == "Auto-Reminder Sent"
    # a second reminder inside the hour is refused with the next allowed time
    again = hcm.post(f"/api/shortlists/{sl['id']}/links/{rc['id']}/remind")
    assert again.status_code == 409 and again.json()["next_allowed_at"] > out["sla"]["reminded_at"] and len(mail(hcm).sent) == n_mail + 1
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET reminded_at = now() - interval '61 minutes' WHERE id=%s", (rc["id"],))
    assert hcm.post(f"/api/shortlists/{sl['id']}/links/{rc['id']}/remind").json()["sla"]["reminders"] == 2


def test_remind_rules_and_escalation(hcm):
    as_role(hcm, "recruiter")
    sl, _, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], n=1, skip=6)
    sid = sl["id"]
    assert hcm.post(f"/api/shortlists/{sid}/links/999999/remind").status_code == 404
    assert as_role(hcm, "viewer").post(f"/api/shortlists/{sid}/links/{rc['id']}/remind").status_code == 403
    as_role(hcm, "recruiter")
    # older than the tenant's threshold (48 h by default) with an answer still owed: escalated, reminded or not
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET created_at = now() - interval '49 hours', expires_at = now() + interval '23 hours' WHERE id=%s", (rc["id"],))
    assert link_of(hcm, sid, rc["id"])["sla"]["state"] == "SLA Escalated" and link_of(hcm, sid, bm["id"])["sla"]["state"] is None
    assert hcm.post(f"/api/shortlists/{sid}/links/{rc['id']}/remind").json()["sla"] | {"reminded_at": None} == {
        "state": "SLA Escalated", "reminded_at": None, "reminders": 1}
    # once the reviewer has answered for everyone there is nothing to chase: no state, and a reminder is refused
    ref = hcm.get(f"/api/guest/{rc['token']}").json()["profiles"][0]["ref"]
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref, "action": "Approve Candidate"}).status_code == 200
    got = link_of(hcm, sid, rc["id"])["sla"]
    assert got["state"] is None and got["reminders"] == 1
    assert hcm.post(f"/api/shortlists/{sid}/links/{rc['id']}/remind").status_code == 409
    # a revoked link is not chased
    hcm.post(f"/api/links/{bm['id']}/revoke")
    assert hcm.post(f"/api/shortlists/{sid}/links/{bm['id']}/remind").status_code == 409


def trail(c, sid):
    r = c.get(f"/api/shortlists/{sid}/export?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"]
    return r.text, list(csv.DictReader(io.StringIO(r.text)))


def test_csv_trail_names_by_role_and_never_a_token_or_address(hcm):
    as_role(hcm, "recruiter")
    sl, rows, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], skip=7)
    ref = hcm.get(f"/api/guest/{rc['token']}").json()["profiles"][0]["ref"]
    why = "=HYPERLINK(1) Exposure limit breached on two facilities"
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref, "action": "Decline", "reason": why}).status_code == 200
    text, lines = trail(hcm, sl["id"])
    assert list(lines[0]) == ["job", "unit", "person", "name", "reviewer", "decision", "reason", "answered_at", "stage", "stage_reason", "interview_at", "start_date"]
    assert len(lines) == 4 and [l["reviewer"] for l in lines] == ["Branch Manager", "Risk Committee"] * 2
    assert lines[0]["person"] == ref and lines[0]["name"] == rows[0]["display_name"] and lines[0]["decision"] == "Pending" and lines[0]["stage"] == "Submitted"
    assert lines[1]["decision"] == "Decline" and lines[1]["reason"].startswith("'=HYPERLINK") and lines[1]["answered_at"]
    assert "@" not in text and bm["token"] not in text and rc["token"] not in text and "/g/" not in text
    # rejecting with a reason: the stage and its reason are on the shortlist item and in the trail
    item = hcm.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
    assert item["exit_reason"] is None
    r = hcm.post(f"/api/submittals/{item['submittal_id']}/status", json={"status": "REJECTED", "reason": "  Failed the credit committee interview  "})
    assert r.status_code == 200 and r.json()["status"] == "REJECTED" and r.json()["next_status"] is None
    item = hcm.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
    assert item["status"] == "REJECTED" and item["exit_reason"] == "Failed the credit committee interview" and item["next_status"] is None
    _, after = trail(hcm, sl["id"])
    assert after[0]["stage"] == "Rejected" and after[0]["stage_reason"] == "Failed the credit committee interview" and after[2]["stage_reason"] == ""
    # a viewer reads the same trail by alias only
    _, v = trail(as_role(hcm, "viewer"), sl["id"])
    assert all(l["name"] == "" for l in v) and v[1]["person"] == ref and v[1]["decision"] == "Decline"
    as_role(hcm, "recruiter")
    assert hcm.get(f"/api/shortlists/{sl['id']}/export?format=pdf").status_code == 400
    assert hcm.get("/api/shortlists/999999/export?format=csv").status_code == 404
    assert events(hcm, "shortlist.exported")[-1]["props"]["format"] == "csv"


def test_csv_trail_on_a_blind_tenant_carries_aliases_only(sa):
    as_role(sa, "recruiter")
    cl = {"audience": "Client lead", "email": "client.lead@client-pod.example"}
    sl, rows, (lk,) = send(sa, "si-java", [cl], skip=2)
    text, lines = trail(sa, sl["id"])
    assert len(lines) == 2 and all(l["name"] == "" and l["person"].startswith("Engineer #") and l["reviewer"] == "Client lead" for l in lines)
    assert "@" not in text and lk["token"] not in text
    assert all(r["display_name"] not in text for r in rows if not r["display_name"].startswith("Engineer #"))
    # another pod reads neither the trail nor the reminder route
    sa.cookies.set("ats_pod", "pod-eu")
    as_role(sa, "pod_lead")
    try:
        assert sa.get(f"/api/shortlists/{sl['id']}/export?format=csv").status_code == 404
        assert sa.post(f"/api/shortlists/{sl['id']}/links/{lk['id']}/remind").status_code == 404
    finally:
        sa.cookies.delete("ats_pod")
        as_role(sa, "recruiter")


def test_reminder_omits_withdrawn_people_from_waiting_and_total(hcm):
    as_role(hcm, "recruiter")
    sl, _, (_, rc) = send(hcm, "cb-ccm", [BM, RC], skip=4)
    sid = sl["id"]
    people = hcm.get(f"/api/shortlists/{sid}").json()["items"]
    remind = f"/api/shortlists/{sid}/links/{rc['id']}/remind"
    for i, person in enumerate(people):
        assert hcm.post(f"/api/submittals/{person['submittal_id']}/status",
                        json={"status": "WITHDRAWN", "reason": "Role paused"}).status_code == 200
        if i == 0:
            assert hcm.post(remind).status_code == 200
            assert "1 of 1 candidates" in mail(hcm).sent[-1]["body"]
    assert link_of(hcm, sid, rc["id"])["sla"]["state"] is None
    assert hcm.post(remind).json()["detail"] == "no outstanding answers on this link"
