"""GET /api/pool: the shared talent pool (shape, filters, counts semantics, pod RLS, Carbon)."""
from conftest import as_role
from fastapi.testclient import TestClient

STATUSES = {"available", "soft_locked", "hard_locked", "placed", "bench"}
ITEM_KEYS = {"candidate_id", "cv_id", "ref", "role", "years", "skills", "source", "agency_owned_until", "bench_rolloff_date", "lock", "seen_in", "stages"}


def lead_of(app, pod: str, ip: str):
    c = as_role(TestClient(app), "pod_lead")
    c.headers["cf-connecting-ip"] = ip
    c.post("/api/session", json={"role": "pod_lead", "pod": pod})
    return c


def test_shape_and_silico_numbers(sa):
    p = sa.get("/api/pool?limit=500").json()
    assert set(p) == {"total", "counts", "pods", "items"} and set(p["counts"]) == STATUSES
    assert len(p["pods"]) == 6 and sum(x["demands"] for x in p["pods"]) == 12
    assert {"id", "name", "demands", "engineers"} == set(p["pods"][0])
    assert p["total"] == len(p["items"]) == 52  # 54 engineers in the seed; 2 sit in a demo batch until someone uploads it
    assert p["counts"]["soft_locked"] == 4 and p["counts"]["hard_locked"] == 2 and p["counts"]["placed"] == 2 and p["counts"]["bench"] == 6
    for i in p["items"]:
        assert set(i) == ITEM_KEYS
        assert i["ref"].startswith("Engineer #") and len(i["skills"]) <= 5 and len(i["seen_in"]) <= 5
        scores = [s["score"] for s in i["seen_in"]]
        assert scores == sorted(scores, reverse=True)
    assert sum(1 for i in p["items"] if len(i["seen_in"]) > 1) >= 15  # one shared pool: many people ranked in more than one pod
    assert sum(1 for i in p["items"] if i["agency_owned_until"]) == 3
    assert all(i["role"] for i in p["items"]) and sum(1 for i in p["items"] if i["years"]) > 40
    refs = [i["ref"] for i in p["items"]]
    assert len(set(refs)) == len(refs)
    client_names = [r["client_name"] for r in _pods(sa)]
    assert not any(n in str(p) for n in client_names)


def _pods(c):
    with c.app_.state.db.tx(None) as cur:
        cur.execute("SELECT * FROM pods ORDER BY id")
        return cur.fetchall()


def test_filters_and_counts_semantics(sa):
    full = sa.get("/api/pool").json()
    soft = sa.get("/api/pool?status=soft_locked").json()
    assert soft["counts"] == full["counts"]  # counts ignore the status filter
    assert soft["total"] == full["counts"]["soft_locked"] == len(soft["items"])
    assert all(i["lock"]["status"] == "SOFT_LOCKED" for i in soft["items"])
    bench = sa.get("/api/pool?status=bench").json()
    assert bench["total"] == 6 and all(i["bench_rolloff_date"] for i in bench["items"])
    pod = full["pods"][0]
    scoped = sa.get(f"/api/pool?pod={pod['id']}").json()
    assert scoped["pods"] == full["pods"]  # pods always describe the whole visible pool
    assert scoped["total"] == pod["engineers"] == sum(scoped["counts"][s] for s in ("available", "soft_locked", "hard_locked", "placed"))
    assert all(any(s["pod"] == pod["name"] for s in i["seen_in"]) or i["lock"]["pod"] == pod["name"] for i in scoped["items"])
    q = sa.get("/api/pool?q=java").json()
    assert 0 < q["total"] < full["total"]
    assert all("java" in " ".join([i["ref"], i["role"], *i["skills"]]).lower() for i in q["items"])
    page = sa.get("/api/pool?limit=5&offset=5").json()
    assert page["total"] == full["total"] and [i["candidate_id"] for i in page["items"]] == [i["candidate_id"] for i in full["items"][5:10]]
    one = sa.get(f"/api/pool?q={full['items'][3]['ref'].replace('#', '%23')}").json()
    assert one["total"] == 1 and one["items"][0]["candidate_id"] == full["items"][3]["candidate_id"]
    assert sa.get("/api/pool?status=nonsense&limit=x").json()["total"] == full["total"]


def test_pod_lead_sees_only_its_pod(sa):
    full = sa.get("/api/pool").json()
    names = {p["id"]: p["name"] for p in full["pods"]}
    locked = [i for i in full["items"] if i["lock"]["status"] != "AVAILABLE" and i["lock"]["pod"]]
    target = locked[0]
    own = next(pid for pid, n in names.items() if n != target["lock"]["pod"] and any(n == s["pod"] for s in target["seen_in"])) \
        if any(s["pod"] != target["lock"]["pod"] for s in target["seen_in"]) else None
    pid = own or next(iter(names))
    lead = lead_of(sa.app_, pid, "198.51.100.71")
    p = lead.get("/api/pool?limit=500").json()
    assert [x["id"] for x in p["pods"]] == [pid]
    assert {s["pod"] for i in p["items"] for s in i["seen_in"]} <= {names[pid]}
    other = set(names.values()) - {names[pid]}
    assert not any(i["lock"]["pod"] in other for i in p["items"])  # another pod's lock shows its status, never its pod
    assert not any(c["client_name"] in str(p) for c in _pods(sa))
    assert p["total"] == next(x for x in full["pods"] if x["id"] == pid)["engineers"]
    if own:
        mine = next(i for i in p["items"] if i["candidate_id"] == target["candidate_id"])
        assert mine["lock"] == {"status": target["lock"]["status"], "pod": None, "since": None, "blocks": True}  # Silico holds finalists for one pod


def test_viewer_refused(sa):
    c = TestClient(sa.app_)
    assert c.get("/api/pool").status_code == 403


def test_carbon_names_and_no_pods(hcm):
    p = hcm.get("/api/pool").json()
    assert p["pods"] == [] and p["total"] == len(p["items"]) > 0
    assert all(not i["ref"].startswith("Candidate #") for i in p["items"])
    assert all(i["lock"]["pod"] is None for i in p["items"])
    assert all(s["pod"] is None for i in p["items"] for s in i["seen_in"])
