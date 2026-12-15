import json

from ats_core import guest as guestmod
from ats_core.memo import Memo


def first_job(c):
    return next(j for j in c.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]


def test_failed_scan_is_held_not_served(sa, monkeypatch):
    j = first_job(sa)
    rows = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][:3]
    sl = sa.post("/api/shortlists", json={"job_id": j, "cv_ids": [r["cv_id"] for r in rows]}).json()
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24}).json()
    real, seen = guestmod.residual_pii_scan, []

    def flaky(payload, names=(), employers=()):
        seen.append(1)
        return "FAIL" if len(seen) % 3 == 1 else real(payload, names, employers)

    monkeypatch.setattr(guestmod, "residual_pii_scan", flaky)
    monkeypatch.setattr(guestmod, "BLIND", Memo())  # the send already checked these profiles: a new scanner needs an empty memo
    body = sa.get(f"/api/guest/{link['token']}").json()
    held = body["profiles"][0]
    assert held["held"] and "Held back for a privacy check" in held["held_text"] and "sender has been notified" in held["held_text"]
    blob = json.dumps(held).lower()
    assert held["score"] is None and held["evidence"] == {"parts": []} and held["residual_pii_scan"] == "FAIL"
    assert not any(r["display_name"].lower() in blob for r in rows)
    assert all(not p.get("held") and p["residual_pii_scan"] == "PASS" for p in body["profiles"][1:])
    with sa.app_.state.db.tx(None) as cur:
        cur.execute("SELECT level, props FROM events WHERE name='guardrail.shown' AND props->>'kind'='pii' AND props->>'held'='true'")
        ev = cur.fetchall()
    assert ev and ev[-1]["level"] == "guard"
    view = sa.get(f"/api/shortlists/{sl['id']}").json()
    h = [i for i in view["items"] if i["held"]]
    assert len(h) >= 1 and h[0]["held_reason"]


def test_guest_payload_has_no_raw_lines_or_ids(sa):
    j = first_job(sa)
    rows = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][:3]
    sl = sa.post("/api/shortlists", json={"job_id": j, "cv_ids": [r["cv_id"] for r in rows]}).json()
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24}).json()
    body = sa.get(f"/api/guest/{link['token']}").json()
    for p in body["profiles"]:
        assert "lines" not in p["evidence"] and "cv_id" not in p and "candidate_id" not in p
    blob = json.dumps(body)
    for r in rows:
        assert '"cv_id"' not in blob and '"candidate_id"' not in blob and str(r["display_name"]).lower() not in blob.lower()
