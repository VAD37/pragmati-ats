import pytest
from conftest import as_role, drop, make_client, wait_run
from fastapi.testclient import TestClient


@pytest.fixture(params=[("with_hcm", "cb-ccm", 7), ("standalone", "si-java", 6)])
def profile(request):
    return request.param


@pytest.fixture
def demo(monkeypatch, profile, request):
    mode, job, flagged = profile
    monkeypatch.setenv("ATS_FIXTURE_PROFILE", request.param)
    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")
    app, _, database = make_client(mode)
    try:
        with TestClient(app) as client:
            result = as_role(client, "fde").post("/api/admin/reset?wait=1")
            assert result.status_code == 200, result.text
            yield as_role(client, "recruiter"), job, flagged
    finally:
        drop(database)


def waiting(client, job):
    return {row["key"]: row["waiting"] for row in client.get(f"/api/jobs/{job}/import-sources").json()}


@pytest.mark.parametrize("demo", ["clean"], indirect=True)
def test_clean_imports_and_shortlist_run_from_recorded_results(demo):
    client, job, _ = demo
    assert client.get(f"/api/jobs/{job}/integrity").json() == {"flagged": [], "cleared": 2, "reviewed": 0}
    assert waiting(client, job) == {"upload": None, "jobboard": 3, "agency": 1, "mailbox": 1}

    board = client.post(f"/api/jobs/{job}/intake/pull")
    assert board.status_code == 202, board.text
    assert board.json()["received"] == 3
    run_ids = [board.json()["run_id"]]
    for source in ("agency", "mailbox"):
        imported = client.post(f"/api/jobs/{job}/import", json={"source": source})
        assert imported.status_code == 202, imported.text
        assert imported.json()["n"] == 1
        run_ids.append(imported.json()["batch_id"])

    for run_id in run_ids:
        run = wait_run(client, run_id)
        assert run["cached"] == run["total"] == run["done"]
        assert run["flagged"] == run["fallbacks"] == run["cost_usd"] == 0
    assert waiting(client, job) == {"upload": None, "jobboard": 0, "agency": 0, "mailbox": 0}
    batches = [b for b in client.get(f"/api/jobs/{job}/batches").json() if b["id"] in run_ids]
    assert {b["source"] for b in batches} == {"jobboard", "agency", "mailbox"}
    assert all(b["duplicates"] == b["no_text"] == b["flagged"] == b["failed"] == 0 for b in batches)
    rows = client.get(f"/api/jobs/{job}/ranked").json()["rows"]
    assert len(rows) == len({r["candidate_id"] for r in rows}) == 7
    assert all(r["screened_by"] == "ai" and r["ingest"] == "complete" for r in rows)

    chosen = [r["cv_id"] for r in rows if r["band"] in ("A", "B")][:2]
    assert len(chosen) == 2
    shortlist = client.post("/api/shortlists", json={"job_id": job, "cv_ids": chosen, "rationales": {}})
    assert shortlist.status_code == 200, shortlist.status_code
    body = shortlist.json()
    assert body["check"]["status"] == "passed", body["check"]
    link = client.post(f"/api/shortlists/{body['id']}/links", json={"blind": True})
    assert link.status_code == 200, link.status_code
    guest = client.get(f"/api/guest/{link.json()['token']}")
    assert guest.status_code == 200 and guest.json()["profiles"][0]["residual_pii_scan"] == "PASS"

    remaining = [r["cv_id"] for r in rows if r["cv_id"] not in chosen]
    check = client.post(f"/api/jobs/{job}/second-pass", json={"cv_ids": remaining})
    assert check.status_code == 202, check.text
    wait_run(client, check.json()["run_id"])
    rows = client.get(f"/api/jobs/{job}/ranked").json()["rows"]
    assert len(rows) == 7
    assert all(r["second_pass"]["status"] == "done" and r["second_pass"]["cached"] and r["second_pass"]["cost_usd"] == 0 for r in rows)
    assert client.get(f"/api/jobs/{job}/integrity").json() == {"flagged": [], "cleared": 7, "reviewed": 0}


@pytest.mark.parametrize("demo", ["integrity"], indirect=True)
def test_integrity_deck_has_one_benign_control_and_no_ordinary_inboxes(demo):
    client, job, flagged = demo
    assert waiting(client, job) == {"upload": None, "jobboard": flagged + 1, "agency": 0, "mailbox": 0}
    assert client.get(f"/api/jobs/{job}/ranked").json()["rows"] == []
    pull = client.post(f"/api/jobs/{job}/intake/pull")
    assert pull.status_code == 202, pull.text
    run = wait_run(client, pull.json()["run_id"])
    assert run["total"] == flagged + 1 and run["flagged"] == flagged and run["cost_usd"] == 0

    report = client.get(f"/api/jobs/{job}/integrity").json()
    assert len(report["flagged"]) == flagged and report["cleared"] == 1 and report["reviewed"] == 0
    assert all(r["findings"] for r in report["flagged"])
    rows = client.get(f"/api/jobs/{job}/ranked").json()["rows"]
    control = [r for r in rows if r["integrity"]["status"] == "clear"]
    assert len(control) == 1
    expected = "Phạm Đức Long" if job == "cb-ccm" else "Võ Thanh Tâm"
    assert control[0]["display_name"] == expected
    confirm = client.post(f"/api/jobs/{job}/intake/pull")
    assert confirm.status_code == 200 and confirm.json()["received"] == 0

    flagged_cv = report["flagged"][0]["cv_id"]
    shortlist = client.post("/api/shortlists", json={"job_id": job, "cv_ids": [control[0]["cv_id"], flagged_cv]}).json()
    check = shortlist["check"]
    assert check["status"] == "failed" and {r["cv_id"] for r in check["reasons"]} == {flagged_cv}
    send = client.post(f"/api/shortlists/{shortlist['id']}/links", json={"blind": True})
    assert send.status_code == 409 and send.json()["needs_review"] is True


@pytest.mark.parametrize("demo", ["operational"], indirect=True)
def test_operational_deck_loads_a_duplicate_and_preserves_tenant_cases(demo):
    client, job, _ = demo
    carbon = job == "cb-ccm"
    assert waiting(client, job) == {"upload": None, "jobboard": 0, "agency": 1, "mailbox": int(carbon)}
    rows = client.get(f"/api/jobs/{job}/ranked").json()["rows"]
    marker = "ai_unassessed" if carbon else "assessment_failed"
    assert any(marker in r["flags"] or marker in {f["kind"] for f in r["integrity"]["findings"]} for r in rows)

    sources = {"agency": "duplicates"} | ({"mailbox": "no_text"} if carbon else {})
    for source, field in sources.items():
        imported = client.post(f"/api/jobs/{job}/import", json={"source": source})
        assert imported.status_code == 202, imported.text
        run_id = imported.json()["batch_id"]
        wait_run(client, run_id)
        batches = client.get(f"/api/jobs/{job}/batches").json()
        assert next(b for b in batches if b["id"] == run_id)[field] == 1
