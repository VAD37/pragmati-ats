# ruff: noqa: F811
"""Cross-pod locks on one person: real concurrency (two HTTP clients in threads, a barrier, and a third connection that
holds the person's row so both requests are queued at once). Never a 500, never two winners, never an answer after a placement."""
import os
import threading
import time

import psycopg
import pytest
from conftest import as_role as _as_role
from conftest import sa  # noqa: F401
from fastapi.testclient import TestClient

STEP = {"INTERVIEW_FINAL": {"interview": {"at": "2026-12-21T09:30:00+00:00"}}, "OFFER_ACCEPTED": {"offer": {"start_date": "2027-01-04"}}}  # steps.py


def mv(to):
    """The body of a move: the status plus the data its step takes (an interview time, Silico's start date)."""
    return {"status": to, **STEP.get(to, {})}


def pod_client(sa, pod):
    c = TestClient(sa.app_)  # no lifespan: the module client already started the app
    r = c.post("/api/session", json={"role": "pod_lead", "pod": pod})
    assert r.status_code == 200, r.text
    return c


def person(sa, *job_pods):
    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO candidates(dedupe_hash, display_name) VALUES (%s,'T') RETURNING id", (os.urandom(8).hex(),))
        cid = cur.fetchone()["id"]
        ids = []
        for job, pod in job_pods:
            cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,%s,%s,'INTERVIEW_FINAL') RETURNING id",
                        (cid, job, pod))
            ids.append(cur.fetchone()["id"])
        return cid, ids


def race(sa, cid, calls):
    """Hold the person's row from a third connection, start every call behind a barrier, then let go: all are queued at once."""
    url = sa.app_.state.db.pool.conninfo
    out = [None] * len(calls)
    bar = threading.Barrier(len(calls) + 1)

    def run(i, fn):
        bar.wait()
        out[i] = fn()

    with psycopg.connect(url) as hold:
        hold.execute("SELECT id FROM candidates WHERE id=%s FOR UPDATE", (cid,))
        ts = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(calls)]
        for t in ts:
            t.start()
        bar.wait()
        time.sleep(0.6)  # both requests are now waiting on the row
        hold.commit()
    for t in ts:
        t.join(30)
    return out


def statuses(sa, cid):
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT id, status FROM submittals WHERE candidate_id=%s ORDER BY id", (cid,))
        rows = {r["id"]: r["status"] for r in cur.fetchall()}
        cur.execute("SELECT global_lock_status FROM candidates WHERE id=%s", (cid,))
        return rows, cur.fetchone()["global_lock_status"]


@pytest.fixture()
def pods(sa):
    us, eu = pod_client(sa, "pod-us"), pod_client(sa, "pod-eu")
    yield us, eu
    _as_role(sa, "fde")


@pytest.mark.parametrize("to", ["PLACED", "OFFER_ACCEPTED"])
def test_two_pods_race_one_person_one_wins(sa, pods, to):
    us, eu = pods
    cid, (a, b) = person(sa, ("si-java", "pod-us"), ("si-go", "pod-eu"))
    if to == "PLACED":  # walk both to the step before
        for c, s in ((us, a), (eu, b)):
            assert c.post(f"/api/submittals/{s}/status", json=mv("OFFER_ACCEPTED")).status_code in (200, 409)
        with sa.app_.state.db.tx() as cur:  # set both to OFFER_ACCEPTED directly: the race is the placement
            cur.execute("UPDATE submittals SET status='OFFER_ACCEPTED' WHERE id = ANY(%s)", ([a, b],))
    r1, r2 = race(sa, cid, [lambda: us.post(f"/api/submittals/{a}/status", json=mv(to)),
                            lambda: eu.post(f"/api/submittals/{b}/status", json=mv(to))])
    codes = sorted([r1.status_code, r2.status_code])
    assert codes == [200, 409], (r1.text, r2.text)
    lost = r1 if r1.status_code == 409 else r2
    body = lost.json()  # locked_elsewhere, or (placement) the loser's own submittal was cancelled by the winner while it queued
    assert body.get("reason") == "locked_elsewhere" or "final" in body["detail"], body
    if "reason" in body:
        assert body["lock"]["status"] in ("HARD_LOCKED", "PLACED")
    rows, g = statuses(sa, cid)
    won = a if r1.status_code == 200 else b
    assert rows[won] == to and g == ("PLACED" if to == "PLACED" else "HARD_LOCKED")
    other = b if won == a else a
    assert rows[other] in ("CANCELLED", "OFFER_ACCEPTED", "INTERVIEW_FINAL") and rows[other] != to
    for r in (r1, r2):  # pod isolation: the refusal names no other pod, job or client
        assert "si-" not in r.text and "pod-" not in r.text


def _submitted(sa, *job_pods):
    cid, ids = person(sa, *job_pods)
    with sa.app_.state.db.tx() as cur:
        cur.execute("UPDATE submittals SET status='SUBMITTED' WHERE id = ANY(%s)", (ids,))
    return cid, ids


@pytest.fixture()
def finalist_default(sa, monkeypatch):
    """The default policy (no `exclusive_from`): final interviews in two pods coexist, as on a tenant that locks at the offer."""
    monkeypatch.setitem(sa.app_.state.tenant.raw, "submittal_locks", {**(sa.app_.state.tenant.raw.get("submittal_locks") or {}),
                                                                       "exclusive_from": "OFFER_ACCEPTED"})


def test_soft_locks_coexist_by_default(sa, pods, finalist_default):
    us, eu = pods
    _cid, (a, b) = _submitted(sa, ("si-java", "pod-us"), ("si-go", "pod-eu"))
    for c, s in ((us, a), (eu, b)):
        assert c.post(f"/api/submittals/{s}/status", json=mv("INTERVIEW_FINAL")).status_code == 200


def test_two_pods_race_to_finalist_first_wins(sa, pods):
    """Silico locks from the final interview: two pods move the same person to INTERVIEW_FINAL at once. One 200, one 409, no 500."""
    us, eu = pods
    cid, (a, b) = _submitted(sa, ("si-java", "pod-us"), ("si-go", "pod-eu"))
    r1, r2 = race(sa, cid, [lambda: us.post(f"/api/submittals/{a}/status", json=mv("INTERVIEW_FINAL")),
                            lambda: eu.post(f"/api/submittals/{b}/status", json=mv("INTERVIEW_FINAL"))])
    assert sorted([r1.status_code, r2.status_code]) == [200, 409], (r1.text, r2.text)
    lost = r1 if r1.status_code == 409 else r2
    assert lost.json()["reason"] == "locked_elsewhere" and lost.json()["lock"] == {"status": "SOFT_LOCKED"}
    for r in (r1, r2):
        assert "si-" not in r.text and "pod-" not in r.text
    rows, g = statuses(sa, cid)
    won, other = (a, b) if r1.status_code == 200 else (b, a)
    assert rows[won] == "INTERVIEW_FINAL" and rows[other] == "SUBMITTED" and g == "SOFT_LOCKED"
    loser = eu if won == a else us
    r = loser.post(f"/api/submittals/{other}/status", json=mv("INTERVIEW_FINAL"))
    assert r.status_code == 409 and r.json()["reason"] == "locked_elsewhere", r.text
    assert loser.post(f"/api/submittals/{other}/status", json=mv("OFFER_ACCEPTED")).status_code == 409  # nor any step beyond (one step at a time)


def test_old_double_finalists_first_to_move_on_wins(sa, pods):
    """Two finalists held before the rule (old data): neither is stuck; the first offer wins, the other is then blocked."""
    us, eu = pods
    _cid, (a, b) = person(sa, ("si-java", "pod-us"), ("si-go", "pod-eu"))
    assert us.post(f"/api/submittals/{a}/status", json=mv("OFFER_ACCEPTED")).status_code == 200
    r = eu.post(f"/api/submittals/{b}/status", json=mv("OFFER_ACCEPTED"))
    assert r.status_code == 409 and r.json()["lock"] == {"status": "HARD_LOCKED"}


def _shortlist(sa, job, available_only=False):
    _as_role(sa, "fde")
    rows = [r for r in sa.get(f"/api/jobs/{job}/ranked").json()["rows"] if not available_only or not r.get("lock")][:2]
    sl = sa.post("/api/shortlists", json={"job_id": job, "cv_ids": [r["cv_id"] for r in rows]}).json()
    for why in sl["check"]["reasons"] if sl["check"]["status"] == "failed" else []:
        scope = next(it["integrity"]["review_scope"] for it in sl["items"] if it["cv_id"] == why["cv_id"])
        review = {"decision": "cleared", "note": "checked by hand", "review_scope": scope}
        assert sa.post(f"/api/cvs/{why['cv_id']}/integrity/review", json=review).status_code == 200
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT candidate_id FROM cv_documents WHERE id=%s", (rows[0]["cv_id"],))
        cid = cur.fetchone()["candidate_id"]
    return sl, rows, cid


def _lock_elsewhere(sa, cid, job, pod, status):
    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,%s,%s,'OFFER_ACCEPTED') "
                    "ON CONFLICT (candidate_id, job_id, pod_id) DO UPDATE SET status='OFFER_ACCEPTED' RETURNING id", (cid, job, pod))
        sid = cur.fetchone()["id"]
    if status == "PLACED":
        c = pod_client(sa, pod)
        assert c.post(f"/api/submittals/{sid}/status", json=mv("PLACED")).status_code == 200
    return sid


SEND = {"expiry_hours": 72, "blind": True, "confirm_keyword_only": True, "confirm_unchecked": True}


def test_send_refused_when_a_person_is_hard_locked_elsewhere(sa):
    sl, rows, cid = _shortlist(sa, "si-go")
    _lock_elsewhere(sa, cid, "si-java", "pod-us", "HARD_LOCKED")
    _as_role(sa, "fde")
    draft = next(x for x in sa.get("/api/shortlists?all=1").json() if x["id"] == sl["id"])
    assert draft["n_items"] == len(rows)  # the blocked person still needs a removal action
    r = sa.post(f"/api/shortlists/{sl['id']}/links", json=SEND)
    assert r.status_code == 409 and r.json()["reason"] == "locked" and r.json()["cv_ids"] == [rows[0]["cv_id"]], r.text


def test_live_link_withdraws_and_refuses_answer_after_placement(sa):
    sl, rows, cid = _shortlist(sa, "si-go")
    with sa.app_.state.db.tx() as cur:  # the pod-eu shortlist's own people, freed of any seeded hold
        cur.execute("UPDATE submittals SET status='CANCELLED' WHERE candidate_id=%s AND job_id<>'si-go'", (cid,))
    _as_role(sa, "fde")
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json=SEND)
    assert link.status_code == 200, link.text
    tok = link.json()["token"]
    g = sa.get(f"/api/guest/{tok}").json()
    ref = g["profiles"][0]["ref"]
    _lock_elsewhere(sa, cid, "si-java", "pod-us", "PLACED")
    g = sa.get(f"/api/guest/{tok}").json()
    p = next(x for x in g["profiles"] if x["ref"] == ref)
    assert p == {"ref": ref, "withdrawn": True}
    sa.get(f"/api/guest/{tok}")  # a second open: still one event per (link, person)
    r = sa.post(f"/api/guest/{tok}/answer", json={"ref": ref, "action": g["actions"][0]})
    assert r.status_code == 409 and r.json()["reason"] == "withdrawn"
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM guest_answers WHERE link_id=%s AND ref=%s", (link.json()["id"], ref))
        assert cur.fetchone()["n"] == 0
        cur.execute("SELECT count(*) AS n FROM events WHERE name='candidate.withdrawn' AND props->>'ref'=%s", (ref,))
        assert cur.fetchone()["n"] == 1
    _as_role(sa, "fde")
    item = next(x for x in sa.get(f"/api/shortlists/{sl['id']}").json()["items"] if x["cv_id"] == rows[0]["cv_id"])
    assert item["withdrawn"]["reason"] == "no longer available" and item["withdrawn"]["at"]
    assert "si-java" not in str(g) and "pod-us" not in str(g)


def test_answer_racing_a_placement_is_never_stored_after(sa):
    sl, rows, cid = _shortlist(sa, "si-go")
    with sa.app_.state.db.tx() as cur:
        cur.execute("UPDATE submittals SET status='CANCELLED' WHERE candidate_id=%s AND job_id<>'si-go'", (cid,))
    _as_role(sa, "fde")
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json=SEND).json()
    g = sa.get(f"/api/guest/{link['token']}").json()
    ref = g["profiles"][0]["ref"]
    with sa.app_.state.db.tx() as cur:
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,'si-java','pod-us','OFFER_ACCEPTED') "
                    "ON CONFLICT (candidate_id, job_id, pod_id) DO UPDATE SET status='OFFER_ACCEPTED' RETURNING id", (cid,))
        sid = cur.fetchone()["id"]
    us, guest = pod_client(sa, "pod-us"), TestClient(sa.app_)
    rp, ra = race(sa, cid, [lambda: us.post(f"/api/submittals/{sid}/status", json=mv("PLACED")),
                            lambda: guest.post(f"/api/guest/{link['token']}/answer", json={"ref": ref, "action": g["actions"][0]})])
    assert rp.status_code == 200 and ra.status_code in (200, 409), (rp.text, ra.text)
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT max(a.created_at) AS at FROM guest_answers a WHERE link_id=%s AND ref=%s", (link["id"], ref))
        ans = cur.fetchone()["at"]
        cur.execute("SELECT max(ts) AS at FROM events WHERE name='submittal.moved' AND props->>'candidate_id'=%s AND props->>'to'='PLACED'",
                    (str(cid),))
        placed = cur.fetchone()["at"]
    if ra.status_code == 200:  # stored first, then withdrawn: the log keeps the answer
        assert ans is not None and ans <= placed
    else:
        assert ra.json()["reason"] == "withdrawn" and ans is None
    _as_role(sa, "fde")
    item = next(x for x in sa.get(f"/api/shortlists/{sl['id']}").json()["items"] if x["cv_id"] == rows[0]["cv_id"])
    assert item["withdrawn"] is not None


def _finalist_elsewhere(sa, cid, job="si-java", pod="pod-us"):
    with sa.app_.state.db.tx() as cur:
        cur.execute("UPDATE submittals SET status='CANCELLED' WHERE candidate_id=%s", (cid,))  # free of any seeded hold first
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,%s,%s,'SUBMITTED') "
                    "ON CONFLICT (candidate_id, job_id, pod_id) DO UPDATE SET status='SUBMITTED' RETURNING id", (cid, job, pod))
        sid = cur.fetchone()["id"]
    c = pod_client(sa, pod)
    assert c.post(f"/api/submittals/{sid}/status", json=mv("INTERVIEW_FINAL")).status_code == 200
    return sid, c


def test_finalist_elsewhere_send_refused_list_and_pool_chip(sa):
    sl, rows, cid = _shortlist(sa, "si-go")
    _finalist_elsewhere(sa, cid)
    _as_role(sa, "fde")
    r = sa.post(f"/api/shortlists/{sl['id']}/links", json=SEND)
    assert r.status_code == 409 and r.json()["reason"] == "locked" and r.json()["cv_ids"] == [rows[0]["cv_id"]], r.text
    row = next(x for x in sa.get("/api/jobs/si-go/ranked").json()["rows"] if x["cv_id"] == rows[0]["cv_id"])
    assert row["lock"]["status"] == "SOFT_LOCKED" and row["lock"]["blocks"] is True
    assert sa.get(f"/api/cvs/{rows[0]['cv_id']}?job_id=si-go").json()["lock"]["blocks"] is True
    eu = pod_client(sa, "pod-eu")
    item = next(i for i in eu.get("/api/pool").json()["items"] if i["candidate_id"] == str(cid))
    assert item["lock"]["status"] == "SOFT_LOCKED" and item["lock"]["blocks"] and item["lock"]["pod"] is None
    assert all(st["pod"] != "US FinTech Pod" for st in item["stages"]) and "si-java" not in str(item["stages"])
    us = pod_client(sa, "pod-us")
    mine = next(i for i in us.get("/api/pool").json()["items"] if i["candidate_id"] == str(cid))
    st = next(x for x in mine["stages"] if x["job_id"] == "si-java")
    assert [s["status"] for s in st["steps"]][-1] == "INTERVIEW_FINAL" and st["steps"][-1]["at"]
    _as_role(sa, "fde")


def test_finalist_elsewhere_withdraws_on_live_link_then_release_frees(sa):
    sl, rows, cid = _shortlist(sa, "si-go")
    with sa.app_.state.db.tx() as cur:
        cur.execute("UPDATE submittals SET status='CANCELLED' WHERE candidate_id=%s AND job_id<>'si-go'", (cid,))
    _as_role(sa, "fde")
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json=SEND)
    assert link.status_code == 200, link.text
    tok = link.json()["token"]
    g = sa.get(f"/api/guest/{tok}").json()
    ref = g["profiles"][0]["ref"]
    n_before = next(s for s in sa.get("/api/shortlists").json() if s["id"] == sl["id"])["n_items"]
    sid, us = _finalist_elsewhere(sa, cid)
    g = sa.get(f"/api/guest/{tok}").json()
    assert next(x for x in g["profiles"] if x["ref"] == ref) == {"ref": ref, "withdrawn": True}
    r = sa.post(f"/api/guest/{tok}/answer", json={"ref": ref, "action": g["actions"][0]})
    assert r.status_code == 409 and r.json()["reason"] == "withdrawn"
    _as_role(sa, "fde")
    summary = next(s for s in sa.get("/api/shortlists").json() if s["id"] == sl["id"])
    assert summary["n_items"] == n_before - 1 and summary["withdrawn"] == 1  # "k of n answered" leaves the withdrawn person out
    # release: pod US rejects its finalist; the person is free in every pod again
    assert us.post(f"/api/submittals/{sid}/status", json={"status": "REJECTED", "reason": "client chose another"}).status_code == 200
    g = sa.get(f"/api/guest/{tok}").json()
    assert "withdrawn" not in next(x for x in g["profiles"] if x["ref"] == ref)
    assert sa.post(f"/api/guest/{tok}/answer", json={"ref": ref, "action": g["actions"][0]}).status_code == 200
    _as_role(sa, "fde")
    row = next(x for x in sa.get("/api/jobs/si-go/ranked").json()["rows"] if x["cv_id"] == rows[0]["cv_id"])
    assert "lock" not in row
    ev = [e for e in sa.get("/api/inspector/events").json() if e["name"] == "lock.released"]
    assert ev and "free again" in ev[0]["summary"] and "pod-us" not in ev[0]["summary"]


def test_soft_lock_elsewhere_is_a_notice_by_default(sa, finalist_default):
    sl, rows, cid = _shortlist(sa, "si-go")
    _finalist_elsewhere(sa, cid)
    _as_role(sa, "fde")
    r = sa.post(f"/api/shortlists/{sl['id']}/links", json=SEND)
    assert r.status_code == 200, r.text
    assert {"kind": "soft_locked", "cv_ids": [rows[0]["cv_id"]]} in r.json()["notices"]


def test_one_pod_can_interview_twice_but_accept_only_one_offer(sa, pods):
    us, _ = pods
    cid, (a, b) = _submitted(sa, ("si-java", "pod-us"), ("si-sre-us", "pod-us"))
    for sid in (a, b):
        assert us.post(f"/api/submittals/{sid}/status", json=mv("INTERVIEW_FINAL")).status_code == 200
    results = race(sa, cid, [lambda: us.post(f"/api/submittals/{a}/status", json=mv("OFFER_ACCEPTED")),
                             lambda: us.post(f"/api/submittals/{b}/status", json=mv("OFFER_ACCEPTED"))])
    assert sorted(r.status_code for r in results) == [200, 409]
    assert next(r for r in results if r.status_code == 409).json()["lock"] == {"status": "HARD_LOCKED"}
    assert sorted(statuses(sa, cid)[0].values()) == ["INTERVIEW_FINAL", "OFFER_ACCEPTED"]


def test_withdrawal_closes_only_own_review_and_releases_person(sa):
    _as_role(sa, "fde")
    assert sa.post("/api/admin/reset?wait=1").status_code == 200
    sl, rows, cid = _shortlist(sa, "si-java", available_only=True)
    send_url = f"/api/shortlists/{sl['id']}/links"
    link = sa.post(send_url, json=SEND).json()
    assert "token" in link, link
    guest = f"/api/guest/{link['token']}"
    first, other = sa.get(guest).json()["profiles"]
    answer = {"ref": first["ref"], "action": "Request Interview"}
    assert sa.post(guest + "/answer", json=answer).status_code == 200
    assert statuses(sa, cid)[1] == "AVAILABLE"
    sub = next(x for x in link["submittals"] if x["cv_id"] == rows[0]["cv_id"])
    url = f"/api/submittals/{sub['submittal_id']}/status"
    assert sa.post(url, json=mv("INTERVIEW_FINAL")).status_code == 200
    assert statuses(sa, cid)[1] == "SOFT_LOCKED"
    for bad in (None, " ", {}, "x" * 201):
        assert sa.post(url, json={"status": "WITHDRAWN", "reason": bad}).status_code == 400
    assert statuses(sa, cid)[1] == "SOFT_LOCKED"
    withdraw = {"status": "WITHDRAWN", "reason": "  Project paused  "}
    assert sa.post(url, json=withdraw).json()["global_lock_status"] == "AVAILABLE"
    assert sa.post(url, json=withdraw).json()["moved"] is False
    assert sa.post(url, json=mv("OFFER_ACCEPTED")).status_code == 409
    view = sa.get(f"/api/shortlists/{sl['id']}").json()["items"][0]
    assert (view["status"], view["exit_reason"], view["next_status"]) == ("WITHDRAWN", "Project paused", None)
    assert view["answer"]["action"] == answer["action"]
    profiles = sa.get(guest).json()["profiles"]
    assert profiles[0] == {"ref": first["ref"], "withdrawn": True}
    assert sa.post(guest + "/answer", json=answer).json()["reason"] == "withdrawn"
    assert sa.post(guest + "/answer", json={**answer, "ref": other["ref"]}).status_code == 200
    refusal = sa.post(send_url, json=SEND)
    assert refusal.status_code == 409 and refusal.json()["cv_ids"] == [rows[0]["cv_id"]]
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM events WHERE name='lock.released' AND props->>'candidate_id'=%s", (str(cid),))
        assert cur.fetchone()["n"] == 1
