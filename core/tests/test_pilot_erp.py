# ruff: noqa: F811
"""The pilot delivers a placement to its private simulation without publishing the demo webhook."""
from datetime import datetime

from test_handoff import offer_accepted, place, row, run
from test_pilot_identity import grants, person, pilot_client, sign_in  # noqa: F401

from adapters import bench_erp


def test_pilot_placement_receipt_and_retry(grants, sign_in, monkeypatch):
    monkeypatch.delenv("BENCH_ERP_URL", raising=False)
    monkeypatch.setattr(bench_erp, "now_ict", lambda: datetime.fromisoformat("2026-12-21T09:00:00+07:00"))
    pod = {"id": "pod-us", "name": "US team", "client_name": "US customer"}
    lead = person(1, "pod_lead", pod=pod["id"])
    reviewer = person(2, "guest", audience="Client lead", pod=pod["id"])
    with pilot_client("standalone", grants, [lead, reviewer], pods=[pod], seed=True) as c:
        sign_in(c, lead)
        assert c.get("/mock/bench-erp/placements").status_code == 403
        assert c.post("/mock/bench-erp/placements", json={}).status_code == 403
        assert c.post("/mock/bench-erp/_control", json={"locked": True}).status_code == 403
        sub = offer_accepted(c, "si-java", bench=True)
        assert place(c, sub)["sync"]["state"] == "queued"
        run(c)
        receipt = row(c, sub)
        assert receipt["state"] == "sent" and receipt["attempts"] == 1
        assert receipt["system"] == "Bench ERP (simulated)" and receipt["ref"].startswith("SIM-ERP-PL-")
        # A lost reply retries the same event. The simulation returns the original receipt.
        with c.app_.state.db.tx(None) as cur:
            cur.execute("UPDATE outbox SET status='pending', next_at=now(), receipt=NULL WHERE id=%s", (receipt["id"],))
        run(c)
        again = row(c, sub)
        assert again["state"] == "sent" and again["ref"] == receipt["ref"] and again["attempts"] == 2
        assert len(c.app_.state.ports.hire.received()) == 1
