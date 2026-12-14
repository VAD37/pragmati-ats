"""Duplicate detection keys on the candidate's own contact plus name tokens, never on agency boilerplate."""
from conftest import wait_run

JOB = "si-java"
BODY = "Senior Java Developer, Acme Co, 2015 - 2024\nBuilt Spring Boot microservices with Kafka\nSkills: Java, Spring Boot, Kafka\n"


def _up(c, name, text, files=None):
    r = c.post(f"/api/jobs/{JOB}/cvs", files=[("files[]", (name, text.encode(), "text/plain"))])
    assert r.status_code == 202
    wait_run(c, r.json()["run_id"])


def _rows(c):
    return {r["display_name"]: r for r in c.get(f"/api/jobs/{JOB}/ranked").json()["rows"]}


def test_agency_header_email_does_not_merge_two_people(sa):
    hdr = "Talent Bridge placements | placements@talentbridge.test | +84 28 3822 0000\n"
    _up(sa, "a.txt", hdr + "Pham Quoc Bao\nSenior Backend Engineer\n" + BODY + "Email: bao.pham@mail.test\n")
    _up(sa, "b.txt", hdr + "Le Thu Trang\nSenior Backend Engineer\n" + BODY + "Email: trang.le@mail.test\n")
    rows = _rows(sa)
    assert "Pham Quoc Bao" in rows and "Le Thu Trang" in rows
    assert "duplicate" not in rows["Le Thu Trang"]["flags"]
    assert rows["Pham Quoc Bao"]["candidate_id"] != rows["Le Thu Trang"]["candidate_id"]


def test_same_header_contact_different_names_do_not_merge(sa):
    # no own contact in the body at all; only the shared agency mailbox
    hdr = "Sourced via Talent Bridge hr@talentbridge2.test\n"
    _up(sa, "c.txt", hdr + "Vo Minh Khoa\nBackend Engineer\n" + BODY)
    _up(sa, "d.txt", hdr + "Dang Thi Hoa\nBackend Engineer\n" + BODY)
    rows = _rows(sa)
    assert rows["Vo Minh Khoa"]["candidate_id"] != rows["Dang Thi Hoa"]["candidate_id"]
    assert "Dang Thi Hoa" in rows  # never shown under the first person's name


def test_namesakes_without_contact_are_flagged_not_merged(sa):
    _up(sa, "e.txt", "Nguyen Van Anh\nBackend Engineer\n" + BODY + "Hobby: chess\n")
    _up(sa, "f.txt", "Nguyen Van Anh\nBackend Engineer\n" + BODY + "Hobby: football\n")
    rows = [r for r in sa.get(f"/api/jobs/{JOB}/ranked").json()["rows"] if r["display_name"] == "Nguyen Van Anh"]
    assert len(rows) == 2 and len({r["candidate_id"] for r in rows}) == 2
    assert any("possible_duplicate" in r["flags"] for r in rows)


def test_same_source_reapplication_is_flagged_with_date(sa):
    t = "Hoang Gia Huy\nBackend Engineer\n" + BODY + "Email: huy.hoang@mail.test\n"
    _up(sa, "g1.txt", t)
    _up(sa, "g2.txt", t + "Updated: yes\n")
    rows = [r for r in sa.get(f"/api/jobs/{JOB}/ranked").json()["rows"] if r["display_name"] == "Hoang Gia Huy"]
    assert len(rows) == 2 and len({r["candidate_id"] for r in rows}) == 1
    flagged = [r for r in rows if "duplicate" in r["flags"]]
    assert len(flagged) == 1 and flagged[0]["duplicate_note"].startswith("applied before on 20")
