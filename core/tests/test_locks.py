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
            assert c.post(f"/api/submittals/{s}/status", json={"status": "OFFER_ACCEPTED"}).status_code in (200, 409)
        with sa.app_.state.db.tx() as cur:  # set both to OFFER_ACCEPTED directly: the race is the placement
            cur.execute("UPDATE submittals SET status='OFFER_ACCEPTED' WHERE id = ANY(%s)", ([a, b],))
    r1, r2 = race(sa, cid, [lambda: us.post(f"/api/submittals/{a}/status", json={"status": to}),
                            lambda: eu.post(f"/api/submittals/{b}/status", json={"status": to})])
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


def test_soft_locks_coexist(sa, pods):
    us, eu = pods
    _cid, (a, b) = person(sa, ("si-java", "pod-us"), ("si-go", "pod-eu"))
    with sa.app_.state.db.tx() as cur:
        cur.execute("UPDATE submittals SET status='SUBMITTED' WHERE id = ANY(%s)", ([a, b],))
    for c, s in ((us, a), (eu, b)):
        assert c.post(f"/api/submittals/{s}/status", json={"status": "INTERVIEW_FINAL"}).status_code == 200


def _shortlist(sa, job):
    _as_role(sa, "fde")
    rows = sa.get(f"/api/jobs/{job}/ranked").json()["rows"][:2]
    sl = sa.post("/api/shortlists", json={"job_id": job, "cv_ids": [r["cv_id"] for r in rows]}).json()
    for why in sl["check"]["reasons"] if sl["check"]["status"] == "failed" else []:
        sa.post(f"/api/cvs/{why['cv_id']}/integrity/review", json={"decision": "cleared", "note": "checked by hand"})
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
        assert c.post(f"/api/submittals/{sid}/status", json={"status": "PLACED"}).status_code == 200
    return sid


SEND = {"expiry_hours": 72, "blind": True, "confirm_keyword_only": True, "confirm_unchecked": True}


def test_send_refused_when_a_person_is_hard_locked_elsewhere(sa):
    sl, rows, cid = _shortlist(sa, "si-go")
    _lock_elsewhere(sa, cid, "si-java", "pod-us", "HARD_LOCKED")
    _as_role(sa, "fde")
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
    rp, ra = race(sa, cid, [lambda: us.post(f"/api/submittals/{sid}/status", json={"status": "PLACED"}),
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
