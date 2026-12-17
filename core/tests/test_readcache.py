"""The polled read routes are answered once per role until a write (core/ats_core/readcache.py)."""
import asyncio

import pytest
from ats_core import readcache
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient
from starlette.responses import Response


@pytest.fixture(scope="module")
def c():
    app, _url, name = make_client("with_hcm")
    with TestClient(app) as client:
        as_role(client, "fde")
        client.post("/api/admin/reset?wait=1")
        as_role(client, "recruiter")
        yield client
    drop(name)


def state(r):
    assert r.status_code == 200
    return r.headers.get("X-Read-Cache")


def test_second_read_is_kept_and_a_write_empties_it(c):
    first = c.get("/api/jobs")
    assert state(first) == "miss"
    again = c.get("/api/jobs")
    assert state(again) == "hit" and again.json() == first.json()
    sid = c.get("/api/shortlists?all=1").json()[0]["id"]
    assert state(c.get(f"/api/shortlists/{sid}")) == "miss"
    assert state(c.get(f"/api/shortlists/{sid}")) == "hit"
    job = first.json()[0]["id"]
    assert c.post("/api/shortlists", json={"job_id": job, "cv_ids": []}).status_code == 200  # any write
    assert state(c.get("/api/jobs")) == "miss"
    assert state(c.get(f"/api/shortlists/{sid}")) == "miss"
    assert len(c.get("/api/shortlists?all=1").json()) >= 2  # and the new shortlist is there at once


def test_each_role_has_its_own_answer(c):
    as_role(c, "recruiter")
    c.get("/api/jobs")
    assert state(c.get("/api/jobs")) == "hit"
    as_role(c, "fde")
    assert state(c.get("/api/jobs")) == "miss"
    as_role(c, "recruiter")


def test_other_routes_and_ttl_zero_are_untouched(c, monkeypatch):
    assert "X-Read-Cache" not in c.get("/api/health").headers
    monkeypatch.setenv("ATS_READ_CACHE_S", "0")
    assert "X-Read-Cache" not in c.get("/api/jobs").headers


def test_reads_that_arrive_together_compute_once():
    class Req:
        method = "GET"

        class url:
            path, query = "/api/jobs", ""

    calls = 0

    async def slow(_):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return Response(b"[]", media_type="application/json")

    async def go():
        rc = readcache.ReadCache()
        return await asyncio.gather(*[rc.serve(Req, slow, ("recruiter", None)) for _ in range(8)])

    out = asyncio.run(go())
    assert calls == 1 and all(r.body == b"[]" for r in out)


def test_import_snapshots_follow_writes_and_batch_end(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("ATS_READ_CACHE_S", "20")
    rc = readcache.ReadCache()
    get = SimpleNamespace(method="GET", url=SimpleNamespace(path="/api/jobs/test/ranked", query="include_bench=1"))
    counter = 0

    async def fetch(_):
        nonlocal counter
        counter += 1
        return Response(str(counter).encode(), media_type="application/json")

    async def read(role="recruiter", pod="a"):
        return (await rc.serve(get, fetch, (role, pod))).body

    async def go():
        assert await read() != await read()
        with readcache.importing():
            one = await read()
            readcache.event("file.triaged", {"run_id": 3})
            assert await read() == one
            assert await read(pod="b") != one and await read(role="viewer") != one
            await rc.serve(SimpleNamespace(method="POST"), fetch, ("admin", "a"))
            two = await read()
            assert two != one
            readcache.event("cv.integrity_reviewed", {})
            assert await read() != two
            with readcache.importing():
                nested = await read()
                assert await read() == nested
            assert await read() != nested
            monkeypatch.setattr(readcache, "IMPORT_TTL", 0.001)
            readcache.bump()
            old = await read()
            await asyncio.sleep(0.01)
            assert await read() != old
        assert await read() != await read()

    asyncio.run(go())
