# ruff: noqa: F811
"""Review email: per-audience templates from tenant config, smart links, no PII on a blind email, masked copies, preview before send."""
import json
import re
from urllib.parse import quote

import pytest
from ats_core import mailtpl
from conftest import as_role, hcm, sa  # noqa: F401
from test_flow import BM, OK, RC, events, mail, shortlist

CL = {"audience": "Client lead", "email": "client.lead@client-pod.example"}
ORIGIN = {"origin": "https://demo.test", "host": "demo.test"}  # an Origin counts only when it names this host


def send(c, job, recips, n=2, skip=0, blind=True):
    sl, rows = shortlist(c, job, n, skip=skip)
    r = c.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "blind": blind, "recipients": recips}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return sl, rows, r.json()["links"]


def sent_to(c, audience):
    return next(m for m in reversed(mail(c).sent) if m["audience"] == audience)


def everything(m):
    return json.dumps({k: m.get(k) for k in ("subject", "body", "html", "text")}, ensure_ascii=False)


def test_fill_leaves_out_a_line_with_an_unknown_value():
    assert mailtpl.fill("Headcount {headcount}", {"headcount": 2}) == "Headcount 2"
    assert mailtpl.fill("Headcount {headcount}", {"headcount": None}) is None
    assert mailtpl.fill("Ref {source_ref}", {}) is None
    assert mailtpl.fill_all(["a {x}", "b"], {}) == ["b"]
    assert mailtpl.mask("3fJabcdefgh") == "3fJ…"


def test_carbon_named_send_uses_each_audience_template(hcm):
    as_role(hcm, "recruiter")
    sl, rows, (_bm, rc) = send(hcm, "cb-ccm", [BM, RC], n=2, blind=False)
    r, b = sent_to(hcm, "Risk Committee"), sent_to(hcm, "Branch Manager")
    # what each audience is asked differs; the code path is one
    assert r["subject"].startswith("Risk decision: Corporate Credit Manager") and f"SL-{int(sl['id']):04d}" in r["subject"]
    assert b["subject"].startswith("Approve for interview: Corporate Credit Manager")
    assert "The committee checks" in r["body"] and "The committee checks" not in b["body"]
    assert "Approve each candidate for interview" in b["body"] and "Per candidate: approve" in r["body"]
    assert "Link opens are logged" in r["body"]
    assert "no account needed" not in r["body"] and "records nothing" not in r["html"]
    # job block from the job's criteria, answer-by and expiry in the tenant's time zone, the sender unit
    assert "Corporate Credit Manager · 8+ years" in r["body"] and "Must-haves: Corporate credit appraisal" in r["body"]
    assert re.search(r"Answer by \w{3} \d+ \w{3}, \d\d:\d\d ICT · Link expires", r["body"])
    assert "HR Recruitment, Corporate Banking" in r["body"]
    # one primary link and one deep link per person; a named link shows names
    url = "https://demo.test" + rc["url"]
    assert f"Open shortlist: {url}" in r["body"] and f'href="{url}"' in r["html"] and ">Open shortlist</a>" in r["html"]
    refs = [p["ref"] for p in hcm.get(f"/api/guest/{rc['token']}").json()["profiles"]]
    for ref in refs:
        deep = f"{url}?c={ref.replace(' ', '%20').replace('#', '%23')}"
        assert deep in r["body"] and deep in r["html"]
    assert all(x["display_name"] in r["body"] for x in rows)
    assert re.search(r"\d+% · must-haves \d of \d", r["body"])
    # the reviewer's key is only in the message the mail port took; the outbox keeps a masked copy and drops the rest
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT payload FROM outbox WHERE idempotency_key=%s", (f"review-link-{rc['id']}",))
        ob = cur.fetchone()["payload"]
    assert "html" not in ob and "body" not in ob and rc["token"] not in json.dumps(ob)
    assert ob["view"]["mask"] == rc["token"][:3] + "…" and f"/g/{rc['token'][:3]}…?c=" in ob["view"]["html"]


def test_a_get_never_records_an_answer(hcm):
    as_role(hcm, "recruiter")
    _, _, (rc,) = send(hcm, "cb-ccm", [RC], n=2, skip=2)
    n = len(events(hcm, "guest.answered"))
    g = hcm.get(f"/api/guest/{rc['token']}?c=Candidate%20%2301")
    assert g.status_code == 200
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM guest_answers WHERE link_id=%s", (rc["id"],))
        assert cur.fetchone()["n"] == 0
    assert len(events(hcm, "guest.answered")) == n


def test_carbon_blind_email_holds_no_name(hcm):
    as_role(hcm, "recruiter")
    _, rows, _links = send(hcm, "cb-ccm", [RC], n=3, skip=1, blind=True)
    m = sent_to(hcm, "Risk Committee")
    blob = everything(m).lower()
    for x in rows:
        assert x["display_name"].lower() not in blob
        for tok in x["display_name"].split():
            if len(tok) >= 4:
                assert not re.search(rf"\b{re.escape(tok.lower())}\b", blob), tok
    assert "@" not in m["body"].replace(RC["email"], "") and "Candidate #" in m["body"]


def test_silico_email_is_white_label_and_blind(sa):
    as_role(sa, "recruiter")
    jobs = [j for j in sa.get("/api/jobs").json() if j.get("n_cvs", 1)]
    job = jobs[0]["id"]
    _, rows, _links = send(sa, job, [CL], n=2, blind=False)  # Silico is always blind, whatever the request says
    m = sent_to(sa, "Client lead")
    blob = everything(m).lower()
    assert "pragmati" not in blob and "talentflow" not in blob and "hcm" not in blob
    assert "silico talent" in blob and "engineer #" in blob
    assert all(x["display_name"].lower() not in blob for x in rows)
    assert m["subject"].endswith(f"engineers for {jobs[0]['title']}") and "request an interview" in m["body"]


@pytest.mark.parametrize("client,recipient", [("hcm", RC), ("sa", CL)])
def test_reissue_keeps_the_reviewer_template_and_only_the_fresh_link(request, client, recipient):
    c = as_role(request.getfixturevalue(client), "recruiter")
    job = "cb-ccm" if client == "hcm" else next(j["id"] for j in c.get("/api/jobs").json() if j.get("n_cvs", 1))
    sl, _, (old,) = send(c, job, [recipient], n=1, blind=True)
    original = sent_to(c, recipient["audience"])
    replacement = c.post(f"/api/links/{old['id']}/reissue", headers=ORIGIN)
    assert replacement.status_code == 200, replacement.text
    fresh = replacement.json()
    email = sent_to(c, recipient["audience"])
    assert email["to"] == original["to"] and email["subject"] == original["subject"]
    assert "Must-haves:" in email["body"] and "?c=" in email["html"]
    assert fresh["token"] in everything(email) and old["token"] not in everything(email)
    assert c.get(f"/api/guest/{old['token']}").status_code == 410
    assert c.get(f"/api/guest/{fresh['token']}").json()["audience"] == recipient["audience"]
    view = c.get(f"/api/shortlists/{sl['id']}/links/{fresh['id']}/mail").json()
    assert view["stored"] is True and view["subject"] == email["subject"]
    assert fresh["token"] not in json.dumps(view)


def test_silico_review_draft_tracks_a_competing_reservation_and_release(sa):
    as_role(sa, "recruiter")
    sl, rows, (old,) = send(sa, "si-go", [CL], n=1, blind=True)
    profile = sa.get(f"/api/guest/{old['token']}").json()["profiles"][0]
    deep = f"?c={quote(profile['ref'], safe='')}"
    old_draft = f"/api/shortlists/{sl['id']}/links/{old['id']}/mail"
    assert deep in sa.get(old_draft, headers=ORIGIN).json()["text"]

    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,'si-java','pod-us','SUBMITTED')"
                    " ON CONFLICT (candidate_id, job_id, pod_id) DO UPDATE SET status='SUBMITTED' RETURNING id",
                    (rows[0]["candidate_id"],))
        rival = cur.fetchone()["id"]
    step = f"/api/submittals/{rival}/status"
    booking = sa.post(step, json={"status": "INTERVIEW_FINAL", "interview": {"at": "2026-12-21T09:30:00+00:00"}})
    assert booking.status_code == 200, booking.text
    held = sa.get(old_draft, headers=ORIGIN).json()["text"]
    assert f"{profile['ref']} · No longer available" in held and deep not in held

    replacement = sa.post(f"/api/links/{old['id']}/reissue", headers=ORIGIN)
    assert replacement.status_code == 200, replacement.text
    fresh = replacement.json()
    assert deep not in sent_to(sa, CL["audience"])["body"]
    assert fresh["token"] in sent_to(sa, CL["audience"])["body"]
    release = sa.post(step, json={"status": "WITHDRAWN", "reason": "Competing demand paused"})
    assert release.status_code == 200, release.text
    fresh_draft = sa.get(f"/api/shortlists/{sl['id']}/links/{fresh['id']}/mail", headers=ORIGIN).json()["text"]
    assert deep in fresh_draft and "No longer available" not in fresh_draft


def test_mock_message_route_masks_the_key(hcm):
    as_role(hcm, "recruiter")
    _, _, (bm,) = send(hcm, "cb-ccm", [BM], n=1, skip=5)
    mid = sent_to(hcm, "Branch Manager")["id"]
    lst = hcm.get("/mock/mail/messages").json()
    assert all("url" not in x and "html" not in x and "text" not in x for x in lst)
    one = hcm.get(f"/mock/mail/messages/{mid}").json()
    assert bm["token"] not in json.dumps(one) and f"/g/{bm['token'][:3]}…" in one["html"] and f"/g/{bm['token'][:3]}…" in one["text"]
    assert one["to"].startswith("b***@") and one["subject"].startswith("Approve for interview")
    assert hcm.get("/mock/mail/messages/MAIL-9999").status_code == 404


def test_sender_sees_the_email_as_sent(hcm):
    as_role(hcm, "recruiter")
    sl, _, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], n=2, skip=3, blind=False)
    v = hcm.get(f"/api/shortlists/{sl['id']}/links/{rc['id']}/mail").json()
    assert v["audience"] == "Risk Committee" and v["stored"] is True and v["delivery"]["status"] == "sent" and v["delivery"]["at"]
    assert v["mask"] == rc["token"][:3] + "…" and rc["token"] not in json.dumps(v) and v["subject"].startswith("Risk decision")
    assert hcm.get(f"/api/shortlists/{sl['id']}/links/999999/mail").status_code == 404
    # a viewer reads it too (the shortlist page is open to every role); RLS keeps it inside the deployment
    as_role(hcm, "viewer")
    assert hcm.get(f"/api/shortlists/{sl['id']}/links/{bm['id']}/mail").status_code == 200


def test_preview_makes_no_link_and_spends_nothing(hcm):
    as_role(hcm, "recruiter")
    sl, rows = shortlist(hcm, "cb-ccm", 2, skip=6)
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT (SELECT count(*) FROM guest_links) AS l, (SELECT count(*) FROM outbox) AS o, (SELECT count(*) FROM ai_calls) AS a")
        before = cur.fetchone()
    r = hcm.post(f"/api/shortlists/{sl['id']}/mail-preview", json={"audience": "Risk Committee", "blind": False, "expiry_hours": 48}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["subject"].startswith("Risk decision") and "https://demo.test/g/preview" in p["text"] and 'href="https://demo.test/g/preview?c=' in p["html"]
    assert all(x["display_name"] in p["text"] for x in rows)
    blind = hcm.post(f"/api/shortlists/{sl['id']}/mail-preview", json={"audience": "Branch Manager", "blind": True}).json()
    assert blind["subject"].startswith("Approve for interview") and all(x["display_name"] not in json.dumps(blind) for x in rows)
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT (SELECT count(*) FROM guest_links) AS l, (SELECT count(*) FROM outbox) AS o, (SELECT count(*) FROM ai_calls) AS a")
        assert cur.fetchone() == before
    assert hcm.post(f"/api/shortlists/{sl['id']}/mail-preview", json={"audience": "Risk Committee", "expiry_hours": 5}).status_code == 400
    assert hcm.post("/api/shortlists/999999/mail-preview", json={"audience": "Risk Committee"}).status_code == 404
    as_role(hcm, "viewer")
    assert hcm.post(f"/api/shortlists/{sl['id']}/mail-preview", json={"audience": "Risk Committee"}).status_code == 403


def test_reminder_uses_the_tenant_template(hcm, sa):
    as_role(hcm, "recruiter")
    sl, _, (rc,) = send(hcm, "cb-ccm", [RC], n=2, skip=7)
    assert hcm.post(f"/api/shortlists/{sl['id']}/links/{rc['id']}/remind").status_code == 200
    m = mail(hcm).sent[-1]
    assert m["subject"] == "Reminder: shortlist for review: Corporate Credit Manager"
    assert m["url"] is None and "/g/" not in m["body"] + m["html"] and rc["token"] not in json.dumps(m)
    assert "2 of 2 candidates for Corporate Credit Manager" in m["body"] and "Answer by" in m["body"]
    as_role(sa, "recruiter")
    job = sa.get("/api/jobs").json()[0]["id"]
    ssl, _, (cl,) = send(sa, job, [CL], n=2, skip=2)
    assert sa.post(f"/api/shortlists/{ssl['id']}/links/{cl['id']}/remind").status_code == 200
    m = mail(sa).sent[-1]
    assert m["subject"].startswith("Reminder: ") and "pragmati" not in everything(m).lower()
