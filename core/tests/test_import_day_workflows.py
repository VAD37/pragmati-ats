"""Import receipts with synthetic applicants and mocked source adapters."""
import pytest
from conftest import as_role, cv_text, wait_run

CRITERIA = {
    "title": "Backend Engineer",
    "role_family": "backend",
    "required_years": 4,
    "must_haves": [
        {"text": "Java backend development", "keywords": ["java"]},
        {"text": "Spring Boot services", "keywords": ["spring boot"]},
    ],
    "skills": ["java", "spring boot", "kafka"],
}


def recruiter(client, monkeypatch, host):
    monkeypatch.setitem(client.headers, "cf-connecting-ip", host)
    return as_role(client, "recruiter")


def create_job(client, title):
    response = client.post("/api/jobs", json={"title": title, "criteria": CRITERIA})
    assert response.status_code == 201, response.text
    return f"/api/jobs/{response.json()['id']}"


def source_item(key, data=None, filename="resume.txt"):
    return {"key": key, "file": filename, "data": data if data is not None else cv_text(key)}


def use_agency(client, monkeypatch, items):
    port = next(p for p in client.app.state.ports.cv_sources if p.key == "agency")
    monkeypatch.setattr(port, "items", lambda job: items)
    monkeypatch.setattr(port, "fetch_new", lambda job, seen: [item for item in items if item["key"] not in seen])
    return port


def agency_status(client, job):
    response = client.get(job + "/import-sources")
    assert response.status_code == 200, response.text
    return next(source for source in response.json() if source["key"] == "agency")


def pull(client, job, n, **kwargs):
    response = client.post(job + "/import", json={"source": "agency", **kwargs})
    assert response.status_code == (202 if n else 200), response.text
    body = response.json()
    assert body["n"] == n and body["source"] == "agency"
    if n:
        run = wait_run(client, body["batch_id"])
        assert run["status"] == "done" and run["total"] == run["done"] == n
        return run["items"]
    assert body["batch_id"] is None
    return []


def test_replay_and_version_have_separate_job_receipts(hcm, monkeypatch):
    client = recruiter(hcm, monkeypatch, "198.51.100.51")
    first_job = create_job(client, "Import Day Backend One")
    other_job = create_job(client, "Import Day Backend Two")
    first = source_item("candidate-rev-1")
    revised_data = first["data"] + b"Project: Migrated event consumers to managed Kafka.\n"
    items = [first]
    use_agency(client, monkeypatch, items)
    initial, = pull(client, first_job, 1)
    assert client.get(f"/api/cvs/{initial['cv_id']}/file").content == first["data"]

    # An already-claimed source item retains its original receipt and bytes.
    items[0] = source_item(first["key"], revised_data)
    pull(client, first_job, 0)
    assert client.get(f"/api/cvs/{initial['cv_id']}/file").content == first["data"]

    # A new application key delivers the updated document for the same candidate.
    items.append(source_item("candidate-rev-2", revised_data))
    revision, = pull(client, first_job, 1)
    assert revision["filename"] == initial["filename"]
    assert revision["item_id"] != initial["item_id"] and revision["cv_id"] != initial["cv_id"]
    original, updated = [
        client.get(f"/api/cvs/{item['cv_id']}").json() for item in (initial, revision)
    ]
    assert updated["candidate_id"] == original["candidate_id"]
    assert "duplicate" in updated["flags"]
    assert client.get(f"/api/cvs/{revision['cv_id']}/file").content == revised_data
    pull(client, first_job, 0)

    # Receipt identity is scoped to the job as well as the source.
    assert agency_status(client, other_job)["waiting"] == 2
    copies = pull(client, other_job, 2)
    assert {r["cv_id"] for r in copies}.isdisjoint({initial["cv_id"], revision["cv_id"]})
    assert client.get(f"/api/cvs/{revision['cv_id']}", params={"job_id": other_job.rsplit("/", 1)[-1]}).status_code == 404


def test_duplicate_source_entries_count_once_and_leave_room_for_next_cv(hcm, monkeypatch):
    client = recruiter(hcm, monkeypatch, "198.51.100.52")
    job = create_job(client, "Import Day Overlapping Pages")
    first = source_item("page-overlap-one", filename="first.txt")
    use_agency(client, monkeypatch, [first, first.copy(), source_item("page-overlap-two", filename="second.txt")])
    before = agency_status(client, job)
    response = client.post(job + "/import", json={"source": "agency", "limit": 2})
    assert response.status_code == 202, response.text
    body = response.json()
    run = wait_run(client, body["batch_id"])
    assert (before["waiting"], body["n"]) == (2, 2)
    assert [item["filename"] for item in run["items"]] == ["first.txt", "second.txt"]
    status = agency_status(client, job)
    assert status["waiting"] == 0 and status["last_pull_at"]
    pull(client, job, 0)


@pytest.mark.parametrize("source", [[], {"key": "agency"}], ids=["list", "object"])
def test_invalid_source_shape_is_a_client_error(hcm, source, monkeypatch):
    client = recruiter(hcm, monkeypatch, "198.51.100.53")
    job = "/api/jobs/cb-ccm"
    before = client.get(job + "/batches").json()
    response = client.post(job + "/import", json={"source": source})
    assert response.status_code == 404, response.text
    assert client.get(job + "/batches").json() == before


def test_source_timeout_preserves_waiting_item_for_the_next_pull(hcm, monkeypatch):
    client = recruiter(hcm, monkeypatch, "198.51.100.54")
    job = create_job(client, "Import Day Source Timeout")
    port = use_agency(client, monkeypatch, [source_item("temporarily-unavailable")])
    before = agency_status(client, job)

    def timeout(job_id, seen):
        raise TimeoutError("private upstream configuration")

    with monkeypatch.context() as interrupted:
        interrupted.setattr(port, "fetch_new", timeout)
        response = client.post(job + "/import", json={"source": "agency"})
        assert response.status_code == 503, response.text
        assert "private upstream" not in response.text
        assert client.get(job + "/batches").json() == []
        assert agency_status(client, job) == before

    pull(client, job, 1)
    pull(client, job, 0)
    assert agency_status(client, job)["waiting"] == 0


def test_restricted_job_hides_sources_receipts_and_batch_from_other_roles(hcm, monkeypatch):
    client = as_role(recruiter(hcm, monkeypatch, "198.51.100.55"), "fde")
    job = "/api/jobs/cb-cro"
    use_agency(client, monkeypatch, [source_item("restricted-receipt")])
    response = client.post(job + "/import", json={"source": "agency"})
    assert response.status_code == 202, response.text
    run_id = response.json()["batch_id"]
    assert wait_run(client, run_id)["status"] == "done"
    assert client.get(job + "/batches").status_code == 200
    assert agency_status(client, job)["waiting"] == 0
    routes = [job + "/import-sources", job + "/batches", f"/api/runs/{run_id}"]
    for role in ("recruiter", "branch_manager"):
        as_role(client, role)
        assert [client.get(path).status_code for path in routes] == [404, 404, 404]
    assert as_role(client, "branch_manager").post(job + "/import", json={"source": "agency"}).status_code == 403
    assert as_role(client, "recruiter").post(job + "/import", json={"source": "agency"}).status_code == 404


def test_mixed_language_feed_preserves_evidence_and_manual_review(hcm, monkeypatch):
    client = recruiter(hcm, monkeypatch, "198.51.100.56")
    job = create_job(client, "Import Day Multilingual Documents")
    vietnamese = (
        "Vũ Minh Hạnh\nKinh nghiệm\nLập trình viên backend | 03/2019 – Hiện tại\n"
        "Java, Spring Boot và Kafka cho hệ thống thanh toán.\n"
        "Email: hanh.vu@example.test\n"
    )
    use_agency(client, monkeypatch, [
        source_item("english-application", filename="english.txt"),
        source_item("vietnamese-application", vietnamese.encode(), "hồ-sơ.md"),
        source_item("damaged-application", b"%PDF damaged", "damaged.pdf"),
    ])
    english, translated, damaged = pull(client, job, 3)
    assert english["ingest"] == translated["ingest"] == "complete"
    assert damaged["stage"] == "scored" and damaged["ingest"] == "needs_ocr"
    evidence = client.get(f"/api/cvs/{translated['cv_id']}").json()
    assert any("thanh toán" in line["text"] for line in evidence["lines"])
    assert any("[EMAIL]" in line["text"] for line in evidence["masked_lines"])
    assert all("hanh.vu@example.test" not in line["text"] for line in evidence["masked_lines"])
    unreadable = client.get(f"/api/cvs/{damaged['cv_id']}").json()
    assert unreadable["original_band"] == "D"
    assert unreadable["extraction"]["screened_by"] == "needs_person"
    assert unreadable["extraction"]["fallback_reason"] == "unreadable"
    batches = client.get(job + "/batches").json()
    assert len(batches) == 1 and batches[0]["scored"] == 2 and batches[0]["no_text"] == 1
