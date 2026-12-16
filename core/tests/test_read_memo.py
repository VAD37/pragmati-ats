"""The fast read path answers byte-for-byte what the slow one did (scripts/perf_reads.py, docs/perf.md).

On the seeded demo, each main read is taken twice in a row: once the old way (every score and blind profile computed again, one
job at a time, the whole job ranked for a shortlist or a guest page) and once the new way (memo, batched queries, only the rows
needed). The JSON must be equal. Then a change to a CV's stored lines or to a job's criteria must show at once: the memo is keyed
by content, never by time.
"""
import json

import pytest
from ats_core import guest, memo, views
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient


@pytest.fixture(scope="module", params=["with_hcm", "standalone"])
def c(request):
    app, _url, name = make_client(request.param)
    with TestClient(app) as client:
        as_role(client, "fde")
        client.post("/api/admin/reset?wait=1")
        client.app_ = app
        yield client
    drop(name)


@pytest.fixture
def old_way(monkeypatch):
    """Switch the read path to the old behaviour for the duration of a `with` block."""
    from contextlib import contextmanager

    real_many, real_ranked = views.ranked_many, views.ranked

    def one_by_one(cur, tenant, jobs, *a, **k):
        k.pop("counts_only", None)  # Compare job counts against complete rows, including display metadata.
        return {j["id"]: real_many(cur, tenant, [j], *a, **k)[j["id"]] for j in jobs}

    def whole_job(cur, tenant, job, *a, cv_ids=None, **k):
        return real_ranked(cur, tenant, job, *a, **k)

    @contextmanager
    def on():
        with monkeypatch.context() as m:
            m.setattr(views, "SCORED", memo.Memo(0))  # nothing kept: every row scored again
            m.setattr(guest, "BLIND", memo.Memo(0))
            m.setattr(views, "ranked_many", one_by_one)
            m.setattr(views, "ranked", whole_job)
            yield

    return on


def body(r):
    assert r.status_code == 200, r.text
    return json.dumps(r.json(), sort_keys=True)


def test_main_reads_equal_old_way(c, old_way):
    jobs = c.get("/api/jobs").json()
    sls = c.get("/api/shortlists?all=1").json()
    assert jobs and sls
    paths = ["/api/jobs", "/api/shortlists?all=1", "/api/pool?limit=500"]
    paths += [f"/api/jobs/{j['id']}/ranked?include_bench=1" for j in jobs] + [f"/api/jobs/{j['id']}" for j in jobs[:2]]
    paths += [f"/api/shortlists/{s['id']}" for s in sls]
    big = max(jobs, key=lambda j: j["cv_count"])
    top = [r["cv_id"] for r in c.get(f"/api/jobs/{big['id']}/ranked").json()["rows"] if not r.get("lock")][:3]
    for blind in (True, False):
        sid = c.post("/api/shortlists", json={"job_id": big["id"], "cv_ids": top}).json()["id"]
        link = c.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 72, "blind": blind, "confirm_keyword_only": True,
                                                          "confirm_unchecked": True}).json()
        paths.append(f"/api/guest/{link.get('token') or link['url'].rsplit('/', 1)[-1]}")
    for p in paths:
        with old_way():
            before = body(c.get(p))
        after = body(c.get(p))
        assert after == before, p


def test_memo_follows_content(c, old_way):
    """Same inputs: no new compute. Changed criteria or CV lines: the answer the old way gives, at once."""
    app = c.app_
    job = max(c.get("/api/jobs").json(), key=lambda j: j["cv_count"])["id"]
    path = f"/api/jobs/{job}/ranked?include_bench=1"
    first = body(c.get(path))
    misses = views.SCORED.misses
    assert body(c.get(path)) == first
    assert views.SCORED.misses == misses  # every row came from the memo
    with app.state.db.tx(None) as cur:
        cur.execute("SELECT criteria FROM jobs WHERE id=%s", (job,))
        crit = cur.fetchone()["criteria"]
        cur.execute("SELECT d.id AS cv, l.line_id, l.masked_text FROM cv_documents d JOIN cv_lines l ON l.cv_id=d.id WHERE d.job_id=%s"
                    " AND d.extraction IS NOT NULL ORDER BY d.id, l.page, l.n LIMIT 1 OFFSET 3", (job,))
        line = cur.fetchone()
    edits = [("UPDATE jobs SET criteria = jsonb_set(criteria, '{required_years}', '40') WHERE id=%s", (job,),
              "UPDATE jobs SET criteria=%s WHERE id=%s", (json.dumps(crit), job)),
             ("UPDATE cv_lines SET masked_text='Hobbies: chess' WHERE cv_id=%s AND line_id=%s", (line["cv"], line["line_id"]),
              "UPDATE cv_lines SET masked_text=%s WHERE cv_id=%s AND line_id=%s", (line["masked_text"], line["cv"], line["line_id"]))]
    for do, args, undo, back in edits:
        with app.state.db.tx(None) as cur:
            cur.execute(do, args)
        try:
            n = views.SCORED.misses
            changed = body(c.get(path))
            assert views.SCORED.misses > n
            with old_way():
                assert body(c.get(path)) == changed
        finally:
            with app.state.db.tx(None) as cur:
                cur.execute(undo, back)
        assert body(c.get(path)) == first


def test_jobs_reads_lines_only_for_changed_cvs(c, monkeypatch, old_way):
    db = c.app_.state.db

    def jobs():
        with db.tx("fde") as cur:
            return views.jobs_list(cur, c.app_.state.tenant)

    monkeypatch.setattr(views, "SCORED", memo.Memo(4096))
    baseline = jobs()
    fetched = []
    original = views.lines_for

    def record(cur, ids):
        fetched.extend(ids)
        return original(cur, ids)

    monkeypatch.setattr(views, "lines_for", record)
    assert jobs() == baseline
    assert fetched == []
    with db.tx("fde") as cur:
        cur.execute("SELECT l.cv_id, l.line_id, l.masked_text FROM cv_lines l JOIN cv_documents d ON d.id=l.cv_id"
                    " WHERE d.extraction IS NOT NULL AND d.source_type <> 'internal_bench' LIMIT 1")
        line = cur.fetchone()

    def replace(text):
        with db.tx(None) as cur:
            cur.execute("UPDATE cv_lines SET masked_text=%s WHERE cv_id=%s AND line_id=%s",
                        (text, line["cv_id"], line["line_id"]))

    replace("Kiểm thử: 新\n• " + line["masked_text"])
    try:
        changed = jobs()
        assert fetched == [line["cv_id"]]
        assert jobs() == changed
        assert fetched == [line["cv_id"]]
        with old_way():
            assert jobs() == changed
    finally:
        replace(line["masked_text"])
    assert jobs() == baseline
