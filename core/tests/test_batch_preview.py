"""Manual imports use the same limits and count documents after expansion and screening."""
import pytest
from conftest import as_role, cv_text, wait_run
from test_imports_cv import JOB, zipped

URL = f"/api/jobs/{JOB}/cvs"


@pytest.mark.parametrize("archive", [False, True])
def test_150_same_names_preview_and_upload(hcm, archive):
    c = as_role(hcm, "recruiter")
    files = {f"folder-{i}/resume.txt": cv_text(f"intake-{archive}-{i}") for i in range(150)}
    batch = ([("files[]", ("all.zip", zipped(files | {"extra.exe": b"other"}), "application/zip"))] if archive else
             [("files[]", ("resume.txt", data, "text/plain")) for data in files.values()])
    before = c.get(f"/api/jobs/{JOB}/batches").json()
    preview = c.post(URL + "?dry_run=true", files=batch)
    assert preview.status_code == 200, preview.text
    est = preview.json()
    assert est["n_files"] == est["cold_files"] == 150
    assert est["modal"] and 0 < est["est_cost_usd"] <= est["run_limit_usd"] == 0.099
    assert len(est["skipped"]) == int(archive)
    assert c.get(f"/api/jobs/{JOB}/batches").json() == before
    r = c.post(URL, files=batch)
    assert r.status_code == 202, r.text
    run = wait_run(c, r.json()["run_id"], tries=600)
    assert run["status"] == "done" and run["done"] == run["total"] == len(run["items"]) == 150
    assert {item["filename"] for item in run["items"]} == {"resume.txt"}
    assert len({item["item_id"] for item in run["items"]}) == len({item["cv_id"] for item in run["items"]}) == 150
    assert all(item["stage"] == "scored" and item["cv_id"] for item in run["items"])
    warm = c.post(URL + "?dry_run=true", files=batch).json()
    assert warm["cached_files"] == 150 and warm["est_cost_usd"] == 0 and not warm["modal"]


def test_preview_counts_manual_and_skips(hcm):
    batch = [("files[]", ("batch.zip", zipped({"cv.txt": cv_text("fresh"), "a.exe": b"x"}), "application/zip")),
             ("files[]", ("photo.jpg", b"\xff\xd8\xff" + bytes(300), "image/jpeg"))]
    est = hcm.post(URL + "?dry_run=true", files=batch).json()
    assert est["n_files"] == 2 and est["manual_files"] == est["cold_files"] == 1
    assert est["cached_files"] == 0 and len(est["skipped"]) == 1


def test_same_name_failure_isolated_and_no_seed_identity(hcm, monkeypatch):
    from ats_core.db import set_setting

    engine = hcm.app_.state.engine
    ingest = engine.ingest_cv
    with engine.db.tx() as cur:
        set_setting(cur, "file_meta", {"resume.txt": {"display_name": "Seed Person", "source_type": "internal_bench"}})

    def fail_one(job, filename, data, *args, **kwargs):
        if data == cv_text("fails"):
            raise ValueError("simulated parser failure")
        return ingest(job, filename, data, *args, **kwargs)

    monkeypatch.setattr(engine, "ingest_cv", fail_one)
    files = [("files[]", ("resume.txt", cv_text(tag), "text/plain")) for tag in ("fails", "works")]
    run = wait_run(hcm, hcm.post(URL, files=files).json()["run_id"])
    assert run["status"] == "partial" and run["done"] == 2
    failed, scored = run["items"]
    assert failed["stage"] == "failed" and failed["cv_id"] is None
    assert scored["stage"] == "scored" and scored["cv_id"]
    with engine.db.tx() as cur:
        cur.execute("SELECT display_name, source_type FROM cv_documents WHERE id=%s", (scored["cv_id"],))
        doc = cur.fetchone()
    assert doc["display_name"] != "Seed Person" and doc["source_type"] == "external_direct"
