"""Open demo (no login, any role): per-IP limits on routes that spend AI or send mail, an upload file cap, a reset that one IP
cannot lock, masked mock-mail addresses, and full override/allowance reasons in the stored props (never in summaries)."""
# ruff: noqa: F811
import asyncio
import json

from conftest import as_role, sa  # noqa: F401
from fastapi.testclient import TestClient

from adapters.mail_mock import KEEP, MockMail


def ip(n):
    return {"cf-connecting-ip": f"198.51.100.{n}"}


def test_upload_limit_and_file_cap(sa):
    codes = [sa.post("/api/jobs/nope/cvs", headers=ip(1)).status_code for _ in range(11)]  # no files: 400, but each try counts
    assert codes[:10] == [400] * 10 and codes[10] == 429
    files = [("files[]", (f"f{i}.txt", b"x", "text/plain")) for i in range(201)]
    r = sa.post("/api/jobs/nope/cvs", files=files, headers=ip(2))
    assert r.status_code == 413 and "200" in r.json()["detail"]


def test_demo_batch_intake_and_link_limits(sa):
    batch = [sa.post("/api/jobs/nope/demo-batch", headers=ip(3)).status_code for _ in range(6)]
    assert 429 not in batch[:5] and batch[5] == 429
    pull = [sa.post("/api/jobs/nope/intake/pull", headers=ip(4)).status_code for _ in range(6)]
    assert 429 not in pull[:5] and pull[5] == 429
    links = [sa.post("/api/shortlists/999999/links", json={"expiry_hours": 7}, headers=ip(5)).status_code for _ in range(21)]
    assert 429 not in links[:20] and links[20] == 429
    assert sa.post("/api/jobs/nope/demo-batch", headers=ip(6)).status_code != 429  # per IP, not site-wide


def test_mock_mail_masks_addresses_and_keeps_newest():
    m = MockMail()
    for i in range(KEEP + 5):
        body = json.dumps({"to": f"reviewer{i}@bank.example", "audience": "Risk", "subject": "s", "url": "https://x/g/secret"})
        asyncio.run(m.deliver(body.encode(), {"Idempotency-Key": f"k{i}"}))
    pub = m.public()
    assert len(m.sent) == KEEP and len(pub) == KEEP
    assert pub[-1]["id"] == f"MAIL-{KEEP + 5:04d}" and len({p["id"] for p in pub}) == KEEP
    assert pub[-1]["to"] == "r***@bank.example" and "reviewer" not in json.dumps(pub) and "secret" not in json.dumps(pub)


def test_long_reasons_stay_in_props_not_in_summaries(sa):
    reason = ("Reviewed by hand against the role: strong treasury background, the keyword rules missed the ALM work. " * 2)[:120]
    j = next(j for j in sa.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]
    row = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][0]
    assert sa.post(f"/api/cvs/{row['cv_id']}/override", json={"job_id": j, "band": "A", "reason": reason}).json() == {"ok": True}
    admin = as_role(TestClient(sa.app), "admin")
    assert admin.post("/api/allowance/requests", json={"amount_usd": 1, "reason": reason}).status_code == 201
    # stored in full and readable in the ops Inspector's event props; never in the summary (export, Grafana, stdout) (review 3, M1)
    insp = sa.get("/api/inspector/events").json()
    ev = sa.get("/api/telemetry/export?what=events&format=json").json()
    for name in ("band.overridden", "allowance.requested"):
        mine = [e for e in insp if e["name"] == name][-1]
        assert mine["props"]["reason"] == reason and reason[:20] not in mine["summary"] and mine["summary"].endswith("with a reason")
        got = [e for e in ev if e["name"] == name][-1]
        assert reason[:20] not in got["summary"] and "reason" not in got["props"]  # the public export never carries free text


def test_one_ip_cannot_lock_the_reset(monkeypatch):
    from types import SimpleNamespace

    from ats_core import security
    from conftest import drop, make_client
    clock = [1000.0]
    monkeypatch.setattr(security, "time", SimpleNamespace(monotonic=lambda: clock[0]))  # the limiters' clock only
    app, _url, name = make_client("standalone")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            for _ in range(6):  # one IP, flat out for an hour: 10 per 10 minutes, then its own 429
                mine = [c.post("/api/admin/reset", headers=ip(7)).status_code for _ in range(11)]
                assert 429 not in mine[:10] and mine[10] == 429
                clock[0] += 601
            clock[0] -= 601  # still inside the same hour for the site-wide window
            assert c.post("/api/admin/reset", headers=ip(8)).status_code in (200, 202)  # a second IP (the presenter) still resets
    finally:
        drop(name)
