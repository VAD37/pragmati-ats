"""Bulk CV import (docs/ux/v2-api.md "Imports"): the external sources as one list, an import as one batch, the batch record read
back from runs, and the upload route opening .zip archives within strict limits (file count, total size, no nesting, no path tricks)."""
import io
import json
import zipfile
from pathlib import Path

from conftest import as_role, cv_text, wait_run

ROOT = Path(__file__).resolve().parents[2]
JOB = "cb-ccm"


def fixture_count(kind: str) -> int:
    return len(json.loads((ROOT / "fixtures" / "intake" / f"carbon-{kind}.json").read_text(encoding="utf-8"))["items"])


def zipped(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in members.items():
            z.writestr(n, b)
    return buf.getvalue()


def sources(c) -> dict:
    r = c.get(f"/api/jobs/{JOB}/import-sources")
    assert r.status_code == 200, r.text
    return {s["key"]: s for s in r.json()}


def test_sources_list_upload_feed_agency_and_mailbox(hcm):
    s = sources(as_role(hcm, "recruiter"))
    assert list(s) == ["upload", "jobboard", "agency", "mailbox"]
    assert s["upload"]["waiting"] is None
    assert s["agency"]["waiting"] == fixture_count("agency") and 20 <= s["agency"]["waiting"] <= 40
    assert s["mailbox"]["waiting"] == fixture_count("mailbox") and 20 <= s["mailbox"]["waiting"] <= 40
    assert all("(demo)" in x["label"] for k, x in s.items() if k != "upload")
    assert "carbon" not in json.dumps(s).lower()


def test_import_rules(hcm):
    as_role(hcm, "viewer")
    assert hcm.post(f"/api/jobs/{JOB}/import", json={"source": "agency"}).status_code == 403
    as_role(hcm, "recruiter")
    assert hcm.post(f"/api/jobs/{JOB}/import", json={"source": "nowhere"}).status_code == 404
    assert hcm.post(f"/api/jobs/{JOB}/import", json={"source": "agency", "limit": 0}).status_code == 400
    assert hcm.post(f"/api/jobs/{JOB}/import", json={"source": "agency", "limit": 10_000}).status_code == 400
    assert hcm.post("/api/jobs/no-such-job/import", json={"source": "agency"}).status_code == 404


def test_import_is_one_batch_and_the_record_reads_back(hcm):
    as_role(hcm, "recruiter")
    before = sources(hcm)["agency"]["waiting"]
    r = hcm.post(f"/api/jobs/{JOB}/import", json={"source": "agency", "limit": 6})
    assert r.status_code == 202, r.text
    b = r.json()
    assert b["n"] == 6
    wait_run(hcm, b["batch_id"])
    s = sources(hcm)
    assert s["agency"]["waiting"] == before - 6 and s["agency"]["last_pull_at"]
    rows = {x["id"]: x for x in hcm.get(f"/api/jobs/{JOB}/batches").json()}
    row = rows[b["batch_id"]]
    assert row["source"] == "agency" and row["total"] == 6 and row["finished_at"]
    assert row["scored"] + row["no_text"] + row["failed"] == 6
    assert {"duplicates", "no_text", "flagged", "cost_usd", "started_at"} <= set(row)
    names = [e["name"] for e in hcm.get("/api/inspector/events").json()] if as_role(hcm, "fde") else []
    assert "cvs.imported" in names


def test_mailbox_batch_counts_its_defects(hcm):
    as_role(hcm, "recruiter")
    r = hcm.post(f"/api/jobs/{JOB}/import", json={"source": "mailbox"})
    assert r.status_code == 202, r.text
    assert r.json()["n"] == fixture_count("mailbox")
    wait_run(hcm, r.json()["batch_id"], tries=600)
    row = next(x for x in hcm.get(f"/api/jobs/{JOB}/batches").json() if x["id"] == r.json()["batch_id"])
    assert row["duplicates"] >= 1 and row["flagged"] >= 1 and row["no_text"] >= 1, row
    assert row["scored"] + row["no_text"] + row["failed"] == row["total"]
    again = hcm.post(f"/api/jobs/{JOB}/import", json={"source": "mailbox"})
    assert again.status_code == 200 and again.json()["n"] == 0  # nothing waiting: never taken twice


def test_zip_upload_opens_cvs_and_skips_the_rest(hcm):
    as_role(hcm, "recruiter")
    z = zipped({"cvs/a.txt": cv_text("zipa"), "b.txt": cv_text("zipb"), "inner.zip": zipped({"c.txt": cv_text("c")}),
                "../../etc/evil.txt": b"x", "setup.exe": b"MZ", "notes/": b""})
    r = hcm.post(f"/api/jobs/{JOB}/cvs", files=[("files[]", ("batch.zip", z, "application/zip")), ("files[]", ("d.txt", cv_text("zipd"), "text/plain"))])
    assert r.status_code == 202, r.text
    run = wait_run(hcm, r.json()["run_id"])
    assert sorted(i["filename"] for i in run["items"]) == ["a.txt", "b.txt", "d.txt"]
    reasons = {s["file"].split("/")[-1]: s["reason"] for s in r.json()["skipped"]}
    assert reasons["inner.zip"] == "archive inside an archive"
    assert reasons["evil.txt"] == "unsafe path in the archive"
    assert reasons["setup.exe"].startswith("not a CV file type")
    row = next(x for x in hcm.get(f"/api/jobs/{JOB}/batches").json() if x["id"] == r.json()["run_id"])
    assert row["source"] == "upload" and row["total"] == 3


def test_zip_limits(hcm):
    as_role(hcm, "recruiter")
    t = hcm.app_.state.tenant
    old = dict(t.raw["intake"])
    try:
        t.raw["intake"]["max_files"] = 2
        z = zipped({f"{i}.txt": cv_text(f"lim{i}") for i in range(3)})
        r = hcm.post(f"/api/jobs/{JOB}/cvs", files=[("files[]", ("many.zip", z, "application/zip"))])
        assert r.status_code == 413 and "at most 2" in r.text
        t.raw["intake"]["max_files"] = 200
        t.raw["intake"]["max_total_mb"] = 0.01  # about 10 KB: a zip bomb's small archive opens past it
        bomb = zipped({"big.txt": b"a" * 200_000})
        assert len(bomb) < 10_000
        r = hcm.post(f"/api/jobs/{JOB}/cvs", files=[("files[]", ("bomb.zip", bomb, "application/zip"))])
        assert r.status_code == 413
        r = hcm.post(f"/api/jobs/{JOB}/cvs", files=[("files[]", ("empty.zip", zipped({"x.exe": b"MZ"}), "application/zip"))])
        assert r.status_code == 400 and "x.exe" in r.text
    finally:
        t.raw["intake"] = old


def test_unreadable_zip_goes_on_as_one_file(hcm):
    as_role(hcm, "recruiter")
    r = hcm.post(f"/api/jobs/{JOB}/cvs", files=[("files[]", ("broken.zip", b"PK\x03\x04" + bytes(300), "application/zip"))])
    assert r.status_code == 202
    assert [i["filename"] for i in wait_run(hcm, r.json()["run_id"])["items"]] == ["broken.zip"]


def test_standalone_lists_its_own_sources(sa):
    s = {x["key"]: x for x in as_role(sa, "recruiter").get("/api/jobs/si-java/import-sources").json()}
    assert list(s) == ["upload", "jobboard", "agency", "mailbox"] and s["agency"]["waiting"] >= 20
