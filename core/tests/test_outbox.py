# ruff: noqa: F811
import asyncio

from ats_core import outbox
from conftest import sa  # noqa: F401


def signed(ev):
    body = outbox.body_of(ev)
    return body, {"X-Signature": outbox.sign(body), "Idempotency-Key": ev["event_id"], "Content-Type": "application/json"}


def test_bench_erp_409_on_repeat_and_signature(sa):
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T12:00:00+07:00", "reset_seen": True})
    body, h = signed({"event_id": "e-1", "kind": "placement"})
    assert sa.post("/mock/bench-erp/placements", content=body, headers=h).status_code == 200
    assert sa.post("/mock/bench-erp/placements", content=body, headers=h).status_code == 409
    assert sa.post("/mock/bench-erp/placements", content=body, headers={**h, "X-Signature": "sha256=bad"}).status_code in (401, 409)
    assert len(sa.get("/mock/bench-erp/rolloffs").json()) == 6


def test_bench_erp_lock_window_and_outbox_retry(sa):
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T01:10:00+07:00", "reset_seen": True})
    body, h = signed({"event_id": "e-2"})
    assert sa.post("/mock/bench-erp/placements", content=body, headers=h).status_code == 423
    with sa.app_.state.db.tx() as cur:
        outbox.enqueue(cur, "placement", "HireEventPort", {"candidate_id": 1}, "k-outbox-1")
    ob = sa.app_.state.outbox
    import os
    os.environ["OUTBOX_BASE_DELAY_S"] = "0"
    asyncio.run(ob.run_once())  # locked: retry
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT status, attempts FROM outbox WHERE idempotency_key='k-outbox-1'")
        assert cur.fetchone() == {"status": "pending", "attempts": 1}
    with sa.app_.state.db.tx() as cur:  # the next try is scheduled after the 01:30 window (at 01:10 that is 20+ minutes away)
        cur.execute("SELECT extract(epoch FROM next_at - now()) AS s FROM outbox WHERE idempotency_key='k-outbox-1'")
        assert 20 * 60 <= cur.fetchone()["s"] <= 25 * 60
        cur.execute("UPDATE outbox SET next_at=now() WHERE idempotency_key='k-outbox-1'")
    sa.post("/mock/bench-erp/_control", json={"now": "2026-12-14T09:00:00+07:00"})
    asyncio.run(ob.run_once())
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT status FROM outbox WHERE idempotency_key='k-outbox-1'")
        assert cur.fetchone()["status"] == "sent"
        cur.execute("SELECT name FROM events WHERE name LIKE 'outbox.%'")
        assert {r["name"] for r in cur.fetchall()} == {"outbox.retry", "outbox.sent"}
    sa.post("/mock/bench-erp/_control", json={"now": None})


def test_outbox_dispatches_by_row_port(sa):
    with sa.app_.state.db.tx() as cur:
        outbox.enqueue(cur, "placement", "NoSuchPort", {"candidate_id": 1}, "k-port-1")
    asyncio.run(sa.app_.state.outbox.run_once())
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT status, last_error FROM outbox WHERE idempotency_key='k-port-1'")
        r = cur.fetchone()
    assert r["status"] == "pending" and "NoSuchPort" in r["last_error"]
