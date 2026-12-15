# ruff: noqa: F811
"""Link security (core/ats_core/linksec.py): access log per link, scope enforced, dead and unknown tokens, flood limit, constant-time
hash check, guest headers, reissue, the CISO's audit CSV, and the token kept out of events, stdout, the outbox and access logs."""
import csv
import io
import json
import logging
import re

from conftest import as_role, hcm, sa  # noqa: F401
from test_flow import BM, OK, RC, events, mail
from test_flow import shortlist as _shortlist

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SAFARI_IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
GUEST_HEADERS = {"cache-control": "no-store", "referrer-policy": "no-referrer", "x-robots-tag": "noindex, nofollow"}


def shortlist(c, job, n=2, skip=0):
    """test_flow's helper, with `skip` wrapped to the sendable rows the job has (each test here wants its own people where it can)."""
    k = sum(1 for r in c.get(f"/api/jobs/{job}/ranked").json()["rows"] if (r.get("lock") or {}).get("status") not in ("HARD_LOCKED", "PLACED"))
    return _shortlist(c, job, n, skip=skip % max(k - n + 1, 1))


def send(c, job, recips, n=2, skip=0, blind=True):
    sl, rows = shortlist(c, job, n, skip=skip)
    r = c.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "blind": blind, "recipients": recips})
    assert r.status_code == 200, r.text
    return sl, rows, r.json()["links"]


def who(ip, ua=CHROME):
    return {"cf-connecting-ip": ip, "user-agent": ua}


def link_of(c, sid, lid):
    return next(l for l in c.get(f"/api/shortlists/{sid}").json()["links"] if l["id"] == lid)


def access(c, lid):
    with c.app_.state.db.tx() as cur:
        cur.execute("SELECT kind, result, client, ip_tag, ref FROM link_access WHERE link_id=%s ORDER BY id", (lid,))
        return cur.fetchall()


def guest_headers_ok(r):
    return all(r.headers.get(k) == v for k, v in GUEST_HEADERS.items())


def test_access_log_scope_and_headers(hcm):
    as_role(hcm, "recruiter")
    sl, _, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], skip=10)
    sid = sl["id"]
    fresh = link_of(hcm, sid, rc["id"])
    assert fresh["opens"] == 0 and fresh["first_opened_at"] is None and fresh["last_opened_at"] is None and fresh["blocked"] == 0
    assert fresh["scope"] == {"shortlist_id": sid, "audience": "Risk Committee", "view": "blind", "actions": ["read", "answer"]}
    g1 = hcm.get(f"/api/guest/{rc['token']}", headers=who("10.1.1.1"))
    g2 = hcm.get(f"/api/guest/{rc['token']}", headers=who("10.1.1.2", SAFARI_IOS))
    assert g1.status_code == g2.status_code == 200 and guest_headers_ok(g1)
    g = g1.json()
    assert g["scope"] == {"view": "blind", "actions": ["read", "answer"], "people": 2}
    ref = g["profiles"][0]["ref"]
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref, "action": "Approve Candidate"}, headers=who("10.1.1.1")).status_code == 200
    bad = hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": "Candidate #99", "action": "Approve Candidate"}, headers=who("10.1.1.1"))
    assert bad.status_code == 400 and bad.json()["detail"] == "unknown profile" and guest_headers_ok(bad)
    log = access(hcm, rc["id"])
    assert [(a["kind"], a["result"]) for a in log] == [("open", "ok"), ("open", "ok"), ("answer", "ok"), ("answer", "refused")]
    assert [a["client"] for a in log[:2]] == ["Chrome · Windows", "Safari · iOS"]
    assert log[2]["ref"] == ref and log[3]["ref"] is None  # a ref outside the shortlist is not stored
    assert all(re.fullmatch(r"[0-9a-f]{12}", a["ip_tag"]) for a in log) and log[0]["ip_tag"] != log[1]["ip_tag"] and log[0]["ip_tag"] == log[2]["ip_tag"]
    assert "10.1.1" not in json.dumps(log, default=str) and rc["token"] not in json.dumps(log, default=str)
    got = link_of(hcm, sid, rc["id"])
    assert got["opens"] == 2 and got["first_opened_at"] <= got["last_opened_at"] and got["blocked"] == 1
    assert link_of(hcm, sid, bm["id"])["opens"] == 0
    listed = next(s for s in hcm.get("/api/shortlists").json() if s["id"] == sid)
    assert {l["id"]: l["opens"] for l in listed["links"]} == {bm["id"]: 0, rc["id"]: 2} and all("scope" in l for l in listed["links"])
    # revoked: 410, logged on the link, scope has no actions left
    rv = hcm.post(f"/api/links/{bm['id']}/revoke").json()
    assert rv["status"] == "revoked" and rv["scope"]["actions"] == []
    dead = hcm.get(f"/api/guest/{bm['token']}", headers=who("10.1.1.3"))
    assert dead.status_code == 410 and dead.json()["detail"]["status"] == "revoked" and guest_headers_ok(dead)
    assert hcm.post(f"/api/guest/{bm['token']}/answer", json={"ref": ref, "action": "Decline"}, headers=who("10.1.1.3")).status_code == 410
    assert [(a["kind"], a["result"]) for a in access(hcm, bm["id"])] == [("open", "revoked"), ("answer", "revoked")]
    assert link_of(hcm, sid, bm["id"])["blocked"] == 2
    # expired: 410 with its own result
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET expires_at = now() - interval '1 minute' WHERE id=%s", (rc["id"],))
    ex = hcm.get(f"/api/guest/{rc['token']}", headers=who("10.1.1.4"))
    assert ex.status_code == 410 and ex.json()["detail"]["status"] == "expired"
    assert access(hcm, rc["id"])[-1]["result"] == "expired" and link_of(hcm, sid, rc["id"])["scope"]["actions"] == []
    # unknown: 404 with the same headers
    nf = hcm.get("/api/guest/" + "A" * 32, headers=who("10.1.1.5"))
    assert nf.status_code == 404 and guest_headers_ok(nf)
    # a staff route keeps its own headers
    assert hcm.get("/api/health").headers.get("x-robots-tag") is None


def test_token_reads_and_answers_only_its_shortlist(hcm):
    as_role(hcm, "recruiter")
    _, _, (a,) = send(hcm, "cb-ccm", [RC], n=1, skip=12)
    _, rows_b, (b,) = send(hcm, "cb-ccm", [RC], n=1, skip=13)
    ga = hcm.get(f"/api/guest/{a['token']}", headers=who("10.2.0.1")).json()
    gb = hcm.get(f"/api/guest/{b['token']}", headers=who("10.2.0.1")).json()
    ref_a, ref_b = ga["profiles"][0]["ref"], gb["profiles"][0]["ref"]
    assert ref_a != ref_b and [p["ref"] for p in ga["profiles"]] == [ref_a]
    assert rows_b[0]["display_name"].lower() not in json.dumps(ga, ensure_ascii=False).lower()
    # link A cannot answer for a person on shortlist B
    r = hcm.post(f"/api/guest/{a['token']}/answer", json={"ref": ref_b, "action": "Approve Candidate"}, headers=who("10.2.0.1"))
    assert r.status_code == 400
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM guest_answers WHERE link_id=%s", (a["id"],))
        assert cur.fetchone()["n"] == 0
    assert access(hcm, a["id"])[-1]["result"] == "refused"
    # a malformed body is refused, not a server error
    r = hcm.post(f"/api/guest/{a['token']}/answer", content=b"not json", headers={**who("10.2.0.1"), "content-type": "application/json"})
    assert r.status_code == 400
    # shapes that can never be a key are unknown without a database read
    for t in ("short", "has space in it 1234567890", "x" * 200, "../../etc/passwd-aaaaaaaaaaaa"):
        assert hcm.get(f"/api/guest/{t}", headers=who("10.2.0.2")).status_code == 404


def test_unknown_token_flood_gets_429(hcm):
    as_role(hcm, "recruiter")
    _, _, (rc,) = send(hcm, "cb-ccm", [RC], n=1, skip=14)
    for i in range(20):
        assert hcm.get(f"/api/guest/guess{i:028d}", headers=who("10.66.0.1")).status_code == 404
    flood = hcm.get("/api/guest/guess" + "9" * 27, headers=who("10.66.0.1"))
    assert flood.status_code == 429 and guest_headers_ok(flood)
    # the guessing IP is held off every guest route, even with a real key; another IP is not
    assert hcm.get(f"/api/guest/{rc['token']}", headers=who("10.66.0.1")).status_code == 429
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={}, headers=who("10.66.0.1")).status_code == 429
    assert hcm.get(f"/api/guest/{rc['token']}", headers=who("10.66.0.2")).status_code == 200


def test_hash_is_compared_in_constant_time(hcm, monkeypatch):
    from ats_core import guest as guestmod

    as_role(hcm, "recruiter")
    _, _, (rc,) = send(hcm, "cb-ccm", [RC], n=1, skip=15)
    import types

    seen, real = [], guestmod.hmac.compare_digest

    def spy(x, y):
        seen.append((x, y))
        return real(x, y)

    monkeypatch.setattr(guestmod, "hmac", types.SimpleNamespace(compare_digest=spy))  # the guest lookup only, not the role cookie check
    assert hcm.get(f"/api/guest/{rc['token']}", headers=who("10.3.0.1")).status_code == 200
    assert seen and all(x == y == guestmod.thash(rc["token"]) for x, y in seen)
    monkeypatch.setattr(guestmod, "hmac", types.SimpleNamespace(compare_digest=lambda x, y: False))  # the comparison decides, not the SQL match alone
    assert hcm.get(f"/api/guest/{rc['token']}", headers=who("10.3.0.1")).status_code == 404
    with hcm.app_.state.db.tx() as cur:  # the database holds the hash only
        cur.execute("SELECT count(*) AS n FROM guest_links WHERE token_hash=%s", (rc["token"],))
        assert cur.fetchone()["n"] == 0


def test_reissue_kills_the_old_key_and_mails_a_new_one(hcm):
    as_role(hcm, "recruiter")
    sl, _, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], skip=16)
    sid = sl["id"]
    ref = hcm.get(f"/api/guest/{rc['token']}", headers=who("10.4.0.1")).json()["profiles"][0]["ref"]
    assert hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref, "action": "Approve Candidate"}, headers=who("10.4.0.1")).status_code == 200
    n_mail = len(mail(hcm).sent)
    r = hcm.post(f"/api/links/{rc['id']}/reissue", json={})
    assert r.status_code == 200, r.text
    new = r.json()
    assert new["id"] != rc["id"] and new["token"] and new["url"] == f"/g/{new['token']}" and new["token"] != rc["token"]
    assert (new["audience"], new["email"], new["status"], new["replaces"]) == ("Risk Committee", RC["email"], "active", rc["id"])
    assert new["delivery"]["status"] == "sent" and new["scope"]["actions"] == ["read", "answer"]
    # the old key is dead at once; the new one opens and carries the reviewer's answer
    assert hcm.get(f"/api/guest/{rc['token']}", headers=who("10.4.0.1")).status_code == 410
    g = hcm.get(f"/api/guest/{new['token']}", headers=who("10.4.0.1")).json()
    assert next(p for p in g["profiles"] if p["ref"] == ref)["answer"]["action"] == "Approve Candidate"
    # one fresh mail to the same address with the new link; the key leaves the outbox once delivered
    m = mail(hcm).sent[-1]
    assert len(mail(hcm).sent) == n_mail + 1 and m["to"] == RC["email"] and m["url"].endswith(new["url"]) and rc["token"] not in json.dumps(m)
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT status, payload FROM outbox WHERE payload->>'link_id' = %s", (str(new["id"]),))
        ob = cur.fetchall()
    assert len(ob) == 1 and ob[0]["status"] == "sent" and "url" not in ob[0]["payload"] and "body" not in ob[0]["payload"]
    ev = events(hcm, "link.reissued")[-1]
    assert ev["props"]["old_link_id"] == rc["id"] and ev["props"]["link_id"] == new["id"] and "reissued the review link for Risk Committee" in ev["summary"]
    assert events(hcm, "link.revoked")[-1]["props"] == {**events(hcm, "link.revoked")[-1]["props"], "link_id": rc["id"], "reissued": True}
    # the shortlist: old revoked, new active; the reviewer counts once, with the answer
    v = hcm.get(f"/api/shortlists/{sid}").json()
    st = {l["id"]: l["status"] for l in v["links"]}
    assert st[rc["id"]] == "revoked" and st[new["id"]] == "active" and st[bm["id"]] == "active"
    d = next(i for i in v["items"] if i["ref"] == ref)["decisions"]
    assert [(x["audience"], x["link_id"], x["action"]) for x in d] == [("Branch Manager", bm["id"], None), ("Risk Committee", new["id"], "Approve Candidate")]
    # rules: the superseded link cannot be reissued again; no address, no reissue; a viewer cannot; unknown is 404
    assert hcm.post(f"/api/links/{rc['id']}/reissue").status_code == 409
    assert hcm.post(f"/api/links/{new['id']}/reissue", json={"expiry_hours": 12}).status_code == 400
    assert hcm.post("/api/links/999999/reissue").status_code == 404
    assert as_role(hcm, "viewer").post(f"/api/links/{new['id']}/reissue").status_code == 403
    as_role(hcm, "recruiter")
    sl2, _ = shortlist(hcm, "cb-ccm", 1, skip=18)
    single = hcm.post(f"/api/shortlists/{sl2['id']}/links", json=OK).json()
    assert hcm.post(f"/api/links/{single['id']}/reissue").status_code == 409
    # an expired link can be reissued too (the reviewer lost the time window)
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET expires_at = now() - interval '1 hour' WHERE id=%s", (bm["id"],))
    again = hcm.post(f"/api/links/{bm['id']}/reissue", json={"expiry_hours": 24}).json()
    assert again["status"] == "active" and again["audience"] == "Branch Manager"


def test_revoke_stops_a_queued_mail_and_cuts_its_key(hcm):
    as_role(hcm, "recruiter")
    as_role(hcm, "fde")
    assert hcm.post("/mock/mail/_control", json={"fail": True}).status_code == 200
    as_role(hcm, "recruiter")
    try:
        _, _, (rc,) = send(hcm, "cb-ccm", [RC], n=1, skip=19)
        assert rc["delivery"]["status"] == "queued"
        with hcm.app_.state.db.tx() as cur:
            cur.execute("SELECT payload FROM outbox WHERE payload->>'link_id' = %s", (str(rc["id"]),))
            assert "url" in cur.fetchone()["payload"]
        hcm.post(f"/api/links/{rc['id']}/revoke")
        with hcm.app_.state.db.tx() as cur:
            cur.execute("SELECT status, last_error, payload FROM outbox WHERE payload->>'link_id' = %s", (str(rc["id"]),))
            ob = cur.fetchone()
        assert ob["status"] == "dead" and ob["last_error"] == "link revoked" and "url" not in ob["payload"] and "body" not in ob["payload"]
        assert rc["token"] not in json.dumps(ob["payload"])
    finally:
        as_role(hcm, "fde")
        hcm.post("/mock/mail/_control", json={"fail": False})
        as_role(hcm, "recruiter")


def audit(c, sid):
    r = c.get(f"/api/shortlists/{sid}/link-audit.csv")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    return r.text, list(csv.DictReader(io.StringIO(r.text)))


def test_audit_csv_for_the_ciso(hcm):
    as_role(hcm, "recruiter")
    sl, rows, (bm, rc) = send(hcm, "cb-ccm", [BM, RC], skip=20)
    sid = sl["id"]
    ref = hcm.get(f"/api/guest/{rc['token']}", headers=who("10.5.0.1")).json()["profiles"][0]["ref"]
    hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref, "action": "Approve Candidate"}, headers=who("10.5.0.1"))
    assert hcm.post(f"/api/shortlists/{sid}/links/{bm['id']}/remind").status_code == 200
    hcm.post(f"/api/links/{bm['id']}/revoke")
    hcm.get(f"/api/guest/{bm['token']}", headers=who("10.5.0.2"))
    with hcm.app_.state.db.tx() as cur:
        cur.execute("UPDATE guest_links SET expires_at = now() - interval '1 minute' WHERE id=%s", (rc["id"],))
    text, got = audit(hcm, sid)
    assert text.splitlines()[0] == "time,event,link_id,audience,address,actor,result,client,ip_tag,person"
    kinds = {(r["event"], r["audience"]) for r in got}
    for k in [("sent", "Branch Manager"), ("sent", "Risk Committee"), ("delivered", "Risk Committee"), ("opened", "Risk Committee"),
              ("answered", "Risk Committee"), ("reminded", "Branch Manager"), ("revoked", "Branch Manager"), ("opened", "Branch Manager"),
              ("expired", "Risk Committee")]:
        assert k in kinds, k
    assert ("expired", "Branch Manager") not in kinds  # revoked first: never "expired" on top
    op = next(r for r in got if r["event"] == "opened" and r["audience"] == "Risk Committee")
    assert op["client"] == "Chrome · Windows" and re.fullmatch(r"[0-9a-f]{12}", op["ip_tag"]) and op["actor"] == "guest" and op["result"] == "ok"
    assert next(r for r in got if r["event"] == "opened" and r["audience"] == "Branch Manager")["result"] == "revoked"
    assert next(r for r in got if r["event"] == "answered")["person"] == ref
    assert next(r for r in got if r["event"] == "sent")["actor"] == "recruiter"
    assert all(r["address"] in ("b***@carbonbank.example", "r***@carbonbank.example") for r in got)
    assert [r["time"] for r in got] == sorted(r["time"] for r in got) and all(r["time"].endswith("Z") for r in got)
    for secret in (bm["token"], rc["token"], BM["email"], RC["email"], "10.5.0.1", *(r_["display_name"] for r_ in rows)):
        assert secret not in text
    assert events(hcm, "link.audit_exported")[-1]["props"]["n"] == len(got)
    assert hcm.get("/api/shortlists/999999/link-audit.csv").status_code == 404


def test_audit_csv_blind_tenant_has_no_candidate_data(sa):
    as_role(sa, "recruiter")
    demands = [j["id"] for j in sa.get("/api/jobs").json()]
    job = next(j for j in demands if sum(1 for r in sa.get(f"/api/jobs/{j}/ranked").json()["rows"] if not r.get("lock")) >= 2)
    sl, rows = shortlist(sa, job, 2)
    lk = sa.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [{"audience": "Client lead", "email": "client.lead@client-pod.example"}]})
    assert lk.status_code == 200, lk.text
    tok = lk.json()["links"][0]["token"]
    g = sa.get(f"/api/guest/{tok}", headers=who("10.6.0.1")).json()
    sa.post(f"/api/guest/{tok}/answer", json={"ref": g["profiles"][0]["ref"], "action": "Request Interview"}, headers=who("10.6.0.1"))
    text, got = audit(sa, sl["id"])
    assert {"sent", "delivered", "opened", "answered"} <= {r["event"] for r in got}
    assert all(r["address"] == "c***@client-pod.example" for r in got)
    for secret in (tok, "client.lead@", *(r_["display_name"] for r_ in rows)):
        assert secret not in text


def test_token_never_in_events_stdout_or_access_log(hcm, capfd):
    from ats_core import linksec

    as_role(hcm, "recruiter")
    capfd.readouterr()
    sl, _, (rc,) = send(hcm, "cb-ccm", [RC], n=1, skip=21)
    ref = hcm.get(f"/api/guest/{rc['token']}", headers=who("10.7.0.1")).json()["profiles"][0]["ref"]
    hcm.post(f"/api/guest/{rc['token']}/answer", json={"ref": ref, "action": "Approve Candidate"}, headers=who("10.7.0.1"))
    new = hcm.post(f"/api/links/{rc['id']}/reissue").json()
    hcm.get(f"/api/guest/{new['token']}", headers=who("10.7.0.1"))
    hcm.get(f"/api/shortlists/{sl['id']}/link-audit.csv")
    out = capfd.readouterr()
    tokens = (rc["token"], new["token"])
    assert not any(t in out.out or t in out.err for t in tokens)
    with hcm.app_.state.db.tx() as cur:
        cur.execute("SELECT props, summary FROM events")
        evs = json.dumps(cur.fetchall(), default=str)
        cur.execute("SELECT payload FROM outbox WHERE status='sent'")
        ob = json.dumps(cur.fetchall(), default=str)
        cur.execute("SELECT * FROM link_access")
        la = json.dumps(cur.fetchall(), default=str)
    assert not any(t in evs or t in ob or t in la for t in tokens)
    # the uvicorn access line is rewritten before it is written
    assert any(isinstance(f, linksec.TokenLogFilter) for f in logging.getLogger("uvicorn.access").filters)
    rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:5", "GET", f"/api/guest/{rc['token']}?x=1", "1.1", 200), None)
    linksec.TokenLogFilter().filter(rec)
    line = rec.getMessage()
    assert rc["token"] not in line and "/api/guest/<token>?x=1" in line
    assert linksec.redact(f"GET /g/{new['token']} and /api/guest/{new['token']}/answer") == "GET /g/<token> and /api/guest/<token>/answer"


def test_mail_link_never_points_at_a_host_the_client_picked(hcm):
    as_role(hcm, "recruiter")
    sl, _ = shortlist(hcm, "cb-ccm", 1, skip=22)
    r = hcm.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": [RC]}, headers={"origin": "https://evil.example"})
    assert r.status_code == 200
    assert "evil.example" not in mail(hcm).sent[-1]["url"] and mail(hcm).sent[-1]["url"].startswith("http://testserver/g/")


def test_client_label_is_coarse():
    from ats_core.linksec import client_label, ip_tag, mask_address

    assert client_label("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15") == "Safari · macOS"
    assert client_label("Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/124.0 Safari/537.36 Edg/124.0") == "Edge · Windows"
    assert client_label("Mozilla/5.0 (X11; Linux x86_64; rv:126.0) Gecko/20100101 Firefox/126.0") == "Firefox · Linux"
    assert client_label("curl/8.5.0") == client_label("Slackbot-LinkExpanding 1.0") == "Script or bot"
    assert client_label(None) == "Unknown"
    assert ip_tag("1.2.3.4") == ip_tag("1.2.3.4") != ip_tag("1.2.3.5") and "1.2.3.4" not in ip_tag("1.2.3.4")
    assert mask_address("risk.committee@carbonbank.example") == "r***@carbonbank.example" and mask_address(None) == ""
