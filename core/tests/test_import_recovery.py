"""Synthetic imports. Simulate interruptions on the single API worker without real files or AI."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import as_role, cv_text, drop, make_client, wait_run
from fastapi.testclient import TestClient

JOB = "cb-ccm"
BASE = f"/api/jobs/{JOB}"


def feed(monkeypatch, port, tags):
    items = [{"file": "cv.txt", "key": tag, "data": cv_text(tag)} for tag in tags]
    monkeypatch.setattr(port, "items", lambda job: items)
    monkeypatch.setattr(port, "fetch_new", lambda job, seen: [i for i in items if i["key"] not in seen])


def test_restart_preserves_scored_receipt_and_releases_unfinished(monkeypatch):
    app, _, name = make_client("with_hcm")
    try:
        with TestClient(app) as c:
            assert as_role(c, "fde").post("/api/admin/reset?wait=1").status_code == 200
            eng = app.state.engine
            feed(monkeypatch, app.state.ports.intake, ["one", "two"])

            async def interrupt(rid, job, files, ai):
                ids = eng.start_run(rid)
                eng.process_item(rid, ids[0], job, *files[0], ai)
                eng._stage(rid, ids[1], "parsed")

            monkeypatch.setattr(eng, "run_async", interrupt)
            rid = c.post(BASE + "/intake/pull").json()["run_id"]
            assert c.get(f"/api/runs/{rid}").json()["done"] == 1
            assert c.post(BASE + "/intake/reset").status_code == 409
            queued = eng.create_run(JOB, ["lost.txt"])
        with TestClient(app) as c:
            as_role(c, "fde")
            feed(monkeypatch, app.state.ports.intake, ["one", "two"])
            assert wait_run(c, queued)["status"] == "partial"
            old = wait_run(c, rid)
            assert old["status"] == "partial" and old["done"] == old["total"] == 2
            assert [i["stage"] for i in old["items"]] == ["scored", "failed"]
            retry = c.post(BASE + "/intake/pull").json()
            assert retry["already_ingested"] == retry["received"] == 1
            new = wait_run(c, retry["run_id"])
            assert new["status"] == "done"
            assert new["items"][0]["cv_id"] != old["items"][0]["cv_id"]
            assert c.post(BASE + "/intake/pull").json()["received"] == 0
            with app.state.db.tx() as cur:
                cur.execute("SELECT item_key, run_id FROM intake_items WHERE job_id=%s", (JOB,))
                assert {r["item_key"]: r["run_id"] for r in cur.fetchall()} == {"one": rid, "two": retry["run_id"]}
    finally:
        drop(name)


def test_partial_retry_same_filename_and_independent_sources(hcm, monkeypatch):
    c = as_role(hcm, "fde")
    state = c.app_.state
    agency = next(p for p in state.ports.cv_sources if p.key == "agency")
    feed(monkeypatch, agency, ["shared", "bad", "other"])
    feed(monkeypatch, state.ports.intake, ["shared"])
    real = state.engine.process_item

    def fail_one(rid, item_id, job, filename, data, meta, ai):
        if data == cv_text("bad"):
            raise RuntimeError("interrupted worker")
        real(rid, item_id, job, filename, data, meta, ai)

    def submit():
        return c.post(BASE + "/import", json={"source": "agency"}).json()

    monkeypatch.setattr(state.engine, "process_item", fail_one)
    run = wait_run(c, submit()["batch_id"])
    assert run["status"] == "partial" and run["done"] == 3
    assert [i["stage"] for i in run["items"]] == ["scored", "failed", "scored"]
    assert len({i["cv_id"] for i in run["items"] if i["cv_id"]}) == 2
    monkeypatch.setattr(state.engine, "process_item", real)
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: submit(), range(2)))
    assert sorted(r["n"] for r in replies) == [0, 1]
    assert wait_run(c, next(r["batch_id"] for r in replies if r["n"]))["status"] == "done"
    board = c.post(BASE + "/intake/pull").json()
    assert board["received"] == 1
    assert wait_run(c, board["run_id"])["status"] == "done"
    assert c.post(BASE + "/intake/reset").status_code == 200
    assert submit()["n"] == 0


def test_claim_registration_rolls_back(hcm, monkeypatch):
    from ats_core import imports

    state = hcm.app_.state
    port = next(p for p in state.ports.cv_sources if p.key == "mailbox")
    feed(monkeypatch, port, ["rollback"])

    def fail(*args, **kwargs):
        raise RuntimeError("event failed")

    with monkeypatch.context() as patch:
        patch.setattr(imports, "emit", fail)
        with pytest.raises(RuntimeError, match="event failed"):
            as_role(hcm, "fde").post(BASE + "/import", json={"source": "mailbox"})
    with state.db.tx() as cur:
        cur.execute("SELECT id FROM runs WHERE job_id=%s AND source='mailbox'", (JOB,))
        assert not cur.fetchall()
    retry = hcm.post(BASE + "/import", json={"source": "mailbox"}).json()
    assert retry["n"] == 1
    assert wait_run(hcm, retry["batch_id"])["status"] == "done"


def test_failed_receipt_rolls_back_cv(hcm, monkeypatch):
    state = hcm.app_.state
    feed(monkeypatch, state.ports.intake, ["receipt"])
    # Reject the final update after the document, score and AI ledger have been written.
    with state.db.tx(None) as cur:
        cur.execute("ALTER TABLE run_items ADD CONSTRAINT simulated_failure"
                    " CHECK (stage <> 'scored' OR filename <> 'cv.txt') NOT VALID")
    try:
        rid = as_role(hcm, "fde").post(BASE + "/intake/pull").json()["run_id"]
        run = wait_run(hcm, rid)
        assert run["status"] == "partial" and run["items"][0]["stage"] == "failed"
        with state.db.tx() as cur:
            cur.execute("SELECT 1 FROM cv_documents WHERE run_id=%s", (rid,))
            assert cur.fetchone() is None
            cur.execute("SELECT 1 FROM ai_calls WHERE run_id=%s", (rid,))
            assert cur.fetchone() is None
    finally:
        with state.db.tx(None) as cur:
            cur.execute("ALTER TABLE run_items DROP CONSTRAINT simulated_failure")
    retry = hcm.post(BASE + "/intake/pull").json()
    assert retry["received"] == 1 and wait_run(hcm, retry["run_id"])["status"] == "done"
