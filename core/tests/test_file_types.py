"""Only .pdf/.txt/.md/.docx are parsed. Everything else is a Band D row for a person, never scored as text, never sent to the model."""
import pymupdf
import pytest
from ats_core.pipeline import parse_file
from conftest import wait_run

JOB = "si-java"


def _locked_pdf() -> bytes:
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), "Secret CV text Java Kafka Spring")
    return d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")


CASES = {
    "photo.jpg": (b"\xff\xd8\xff\xe0" + bytes(range(256)) * 20, "unsupported_type"),
    "scan.png": (b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 20, "unsupported_type"),
    "cv.heic": (b"\x00\x00\x00\x18ftypheic" + bytes(300), "unsupported_type"),
    "old.doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(range(256)) * 10, "unsupported_type"),
    "batch.zip": (b"PK\x03\x04" + bytes(range(256)) * 10, "unsupported_type"),
    "korean.hwp": (b"HWP Document File" + bytes(range(256)) * 10, "unsupported_type"),
    "noext": (b"Java Kafka Spring plain text", "unsupported_type"),
    "locked.pdf": (_locked_pdf(), "encrypted"),
    "broken.pdf": (b"not really a pdf at all", "unreadable"),
    "fake.txt": (b"\x00\x01\x02\xff\xfe binary" + bytes(range(256)), "unsupported_type"),
}


@pytest.mark.parametrize("name", CASES)
def test_parse_marks_unreadable(name):
    data, reason = CASES[name]
    doc = parse_file(name, data)
    assert doc.lines == [] and doc.needs_ocr and doc.meta["unsupported"] == reason


def test_text_and_docx_still_parse():
    assert parse_file("a.md", "Nguyễn Văn An\nJava".encode()).lines
    assert not parse_file("a.txt", b"hello\nworld").needs_ocr


def test_upload_gives_d_rows_with_reason_and_no_ai(sa):
    ev0 = len([e for e in sa.get("/api/inspector/events").json() if e["name"] == "ai.call"])
    files = [("files[]", (n, d, "application/octet-stream")) for n, (d, _r) in CASES.items() if n in ("photo.jpg", "old.doc", "batch.zip", "locked.pdf")]
    r = sa.post(f"/api/jobs/{JOB}/cvs", files=files)
    wait_run(sa, r.json()["run_id"])
    rows = sa.get(f"/api/jobs/{JOB}/ranked").json()["rows"]
    mine = [x for x in rows if "unsupported_file" in x["flags"]]
    assert len(mine) == 4 and all(x["band"] == "D" and x["score"] == 0 for x in mine)
    assert all(x["reason"] and "junior" not in x["reason"] and "Needs OCR" not in x["reason"] for x in mine)
    assert {x["fallback_reason"] for x in mine} == {"unsupported_type", "encrypted"}
    assert len([e for e in sa.get("/api/inspector/events").json() if e["name"] == "ai.call"]) == ev0
