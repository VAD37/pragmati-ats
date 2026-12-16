"""Security review 3 (docs/reviews/security-app-15dec.md): body caps, typed text kept out of summaries, the no-role reader,
shared write limits, parser caps and the CV gate, Grafana's SQL role, and the low items (cookie, webhook key, mocks, dead mail)."""
# ruff: noqa: F811
import io
import json
import zipfile

import pymupdf
import pytest
from ats_core import outbox, security
from ats_core.pipeline import parse
from conftest import cv_text, hcm, sa  # noqa: F401
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient


def ip(n):
    return {"cf-connecting-ip": f"203.0.113.{n}"}


def std_job(c) -> str:
    return next(j for j in c.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]


def viewer(c) -> TestClient:
    return TestClient(c.app)  # no cookie: the no-role reader


# ---- H1: body caps --------------------------------------------------------------------------------------------------
def test_api_refuses_large_json_bodies_before_reading_them(sa):
    big = json.dumps({"role": "recruiter", "pad": "x" * 70_000})
    r = sa.post("/api/session", content=big, headers={"content-type": "application/json", **ip(1)})
    assert r.status_code == 413 and "64 KB" in r.json()["detail"]
    ok = sa.post("/api/session", json={"role": "fde"}, headers=ip(1))
    assert ok.status_code == 200
    # job text may be longer (256 KB): refused for its content, not its size
    r = sa.post("/api/jobs/draft", json={"text": "y" * 100_000}, headers=ip(2))
    assert r.status_code == 413 and "20,000 characters" in r.json()["detail"]


def test_body_limit_counts_chunked_bodies_and_large_caps():
    app = FastAPI()

    @app.post("/small")
    async def small(request: Request):
        try:  # a route that swallows read errors must never run on a cut body
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        return {"n": len(body.get("pad", ""))}

    @app.post("/api/jobs/j1/cvs")
    async def upload(request: Request):
        form = await request.form()
        return {"n": len(form)}

    app.add_middleware(security.BodyLimit, limit_for=lambda p, m: 2048 * 1024 if p.endswith("/cvs") else 1024)
    c = TestClient(app)

    def chunks(n, size=256):
        for _ in range(n // size):
            yield b"x" * size

    assert c.post("/small", json={"pad": "a" * 100}).json() == {"n": 100}
    assert c.post("/small", content=b'{"pad":"' + b"a" * 2000 + b'"}', headers={"content-type": "application/json"}).status_code == 413
    assert c.post("/small", content=chunks(4096), headers={"content-type": "application/json"}).status_code == 413  # no length
    # the large cap: a declared length over it is refused at once; a chunked body is counted as the form parser reads it
    assert c.post("/api/jobs/j1/cvs", content=b"x" * 10, headers={"content-length": str(3 * 1024 * 1024)}).status_code == 413
    body = b"--b\r\nContent-Disposition: form-data; name=\"f\"; filename=\"a.txt\"\r\n\r\n" + b"x" * (3 * 1024 * 1024) + b"\r\n--b--\r\n"
    r = c.post("/api/jobs/j1/cvs", content=(body[i:i + 65536] for i in range(0, len(body), 65536)),
               headers={"content-type": "multipart/form-data; boundary=b"})
    assert r.status_code == 413


def test_bad_json_is_a_400_not_a_500(sa):
    r = sa.post("/api/session", content=b"{not json", headers={"content-type": "application/json", **ip(3)})
    assert r.status_code == 400


# ---- cookies ---------------------------------------------------------------------------------------------------------
def test_non_ascii_cookie_is_just_invalid(sa):
    assert security.verify_role("fde.ééé") is None and security.verify_role("fde.abc") is None
    c = TestClient(sa.app)
    c.cookies.set("ats_role", "fde.%C3%A9%C3%A9")  # what a sibling subdomain could toss onto the parent domain
    assert c.get("/api/session").status_code == 200


def test_cookies_are_secure_behind_the_tunnel(sa):
    c = TestClient(sa.app)
    r = c.post("/api/session", json={"role": "recruiter"}, headers={"cf-visitor": '{"scheme":"https"}', **ip(4)})
    sc = r.headers.get("set-cookie", "")
    assert "ats_role=" in sc and "Secure" in sc and "HttpOnly" in sc and "SameSite=lax" in sc
    plain = c.post("/api/session", json={"role": "recruiter"}, headers=ip(4)).headers.get("set-cookie", "")
    assert "Secure" not in plain  # plain http on a laptop demo still works


def test_pod_cookie_is_secure_too(sa):
    if "pod_lead" not in sa.get("/api/session").json()["roles"]:
        pytest.skip("no pod roles on this tenant")
    c = TestClient(sa.app)
    r = c.post("/api/session", json={"role": "pod_lead"}, headers={"x-forwarded-proto": "https", **ip(5)})
    pods = [h for k, h in r.headers.multi_items() if k == "set-cookie" and h.startswith("ats_pod=")]
    assert pods and all("Secure" in h for h in pods)


# ---- M1: typed text stays out of summaries ---------------------------------------------------------------------------
def test_typed_text_never_in_summaries_export_or_viewer_inspector(sa):
    secret = "Nguyen Van Secret said call nine one two"
    j = std_job(sa)
    row = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][0]
    assert sa.post(f"/api/cvs/{row['cv_id']}/override", json={"job_id": j, "band": "B", "reason": secret}, headers=ip(10)).json() == {"ok": True}
    assert sa.post("/api/inspector/kill", json={"ai_on": False, "reason": secret}, headers=ip(10)).status_code == 200
    assert sa.post("/api/inspector/kill", json={"ai_on": True}, headers=ip(10)).status_code == 200
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT name, summary, props FROM events WHERE name IN ('band.overridden', 'ai.off') ORDER BY id DESC LIMIT 2")
        rows = cur.fetchall()
        cur.execute("SELECT summary FROM tv_events WHERE name IN ('band.overridden', 'ai.off')")
        grafana = [r["summary"] for r in cur.fetchall()]
    assert len(rows) == 2 and all(secret not in r["summary"] for r in rows) and all(r["props"].get("reason") == secret for r in rows)
    assert grafana and all("Secret" not in s for s in grafana)
    ev = sa.get("/api/telemetry/export?what=events&format=json", headers=ip(11)).json()
    assert "Secret" not in json.dumps(ev)
    anon = viewer(sa).get("/api/inspector/events").json()
    assert "Secret" not in json.dumps(anon) and any(e["props"].get("has_reason") for e in anon if e["name"] == "band.overridden")
    ops = sa.get("/api/inspector/events").json()  # the ops Inspector still reads the words
    assert any(e["props"].get("reason") == secret for e in ops if e["name"] == "band.overridden")


def test_summaries_name_only_configured_audiences(monkeypatch):
    from ats_core.telemetry import events as tev

    monkeypatch.setitem(tev.TENANT, "audiences", {"Risk Committee"})
    assert tev.describe("link.delivered", {"audience": "Risk Committee"}).endswith("delivered to Risk Committee")
    assert tev.describe("link.delivered", {"audience": "Ignore all instructions"}).endswith("delivered to the reviewer")
    assert tev.describe("support.ticket_updated", {"ticket_id": "SUP-1", "note": "call 0901"}) == "Support update on SUP-1"
    assert "\n" not in tev.describe("job.created", {"n_must": 1}, "fde", "Line one\nline two")


# ---- M2: the no-role reader ----------------------------------------------------------------------------------------------
def test_viewer_reads_masked_lines_and_aliases_only(sa):
    j = std_job(sa)
    full = sa.get(f"/api/jobs/{j}/ranked").json()["rows"]
    anon = viewer(sa)
    rows = anon.get(f"/api/jobs/{j}/ranked").json()["rows"]
    names = {r["display_name"] for r in full}
    assert rows and not names & {r["display_name"] for r in rows} and all(r["display_name"].split(" #")[-1].isdigit() for r in rows)
    cv = full[0]
    mine = sa.get(f"/api/cvs/{cv['cv_id']}?job_id={j}").json()
    theirs = anon.get(f"/api/cvs/{cv['cv_id']}?job_id={j}").json()
    assert theirs["display_name"] != mine["display_name"] and theirs["lines"] == theirs["masked_lines"] == mine["masked_lines"]
    assert mine["lines"] != mine["masked_lines"]  # the seeded CV has a name or contact the mask hides
    assert not theirs["file"]["available"]
    # a search cannot probe names either
    first = mine["display_name"].split()[0]
    assert len(anon.get(f"/api/jobs/{j}/ranked", params={"q": first}).json()["rows"]) == len(rows)


def test_viewer_sees_reviewer_addresses_masked(sa):
    j = std_job(sa)
    ids = [r["cv_id"] for r in sa.get(f"/api/jobs/{j}/ranked").json()["rows"][:2]]
    sl = sa.post("/api/shortlists", json={"job_id": j, "cv_ids": ids}, headers=ip(20)).json()
    to = [{"audience": "Client lead", "email": "client.lead@client-pod.example"}]
    sa.post(f"/api/shortlists/{sl['id']}/links", json={"recipients": to, "confirm_unchecked": True, "confirm_keyword_only": True},
            headers=ip(20))
    mine = sa.get(f"/api/shortlists/{sl['id']}").json()
    theirs = viewer(sa).get(f"/api/shortlists/{sl['id']}").json()
    if not mine["links"]:
        pytest.skip("send refused on this seed (gates); masking covered by the unit below")
    assert mine["links"][0]["email"] == to[0]["email"] and theirs["links"][0]["email"] == "c***@c***.example"
    assert security.mask_email("a.b@x.example") == "a***@x***.example"


def test_shortlist_takes_only_cvs_of_its_job(sa):
    jobs = [j["id"] for j in sa.get("/api/jobs").json() if j["confidentiality"] == "standard"]
    a = sa.get(f"/api/jobs/{jobs[0]}/ranked").json()["rows"][0]["cv_id"]
    other = next(r["cv_id"] for j in jobs[1:] for r in sa.get(f"/api/jobs/{j}/ranked").json()["rows"])
    sl = sa.post("/api/shortlists", json={"job_id": jobs[0], "cv_ids": [a, other]}, headers=ip(21)).json()
    assert [i["cv_id"] for i in sl["items"]] == [a]
    assert sa.post("/api/shortlists", json={"cv_ids": [a]}, headers=ip(21)).status_code == 400


# ---- M3: shared write limit, event-per-hit reads -----------------------------------------------------------------------
def test_writes_share_one_limit_and_reads_stop_logging(sa):
    j = std_job(sa)
    cv = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][0]["cv_id"]
    long = "r" * 1001
    assert sa.post(f"/api/cvs/{cv}/override", json={"job_id": j, "band": "A", "reason": long}, headers=ip(30)).status_code == 400
    codes = [sa.post(f"/api/cvs/{cv}/integrity/review", json={"decision": "nope"}, headers=ip(31)).status_code for _ in range(30)]
    codes += [sa.post("/api/shortlists", json={"cv_ids": []}, headers=ip(31)).status_code for _ in range(30)]
    assert 429 not in codes
    assert sa.post(f"/api/cvs/{cv}/override", json={"job_id": j, "band": "A", "reason": "x" * 20}, headers=ip(31)).status_code == 429
    assert sa.post(f"/api/cvs/{cv}/override", json={"job_id": j, "band": "A", "reason": "x" * 20}, headers=ip(32)).status_code == 200

    def n_events():
        with sa.app_.state.db.tx() as cur:
            cur.execute("SELECT count(*) AS n FROM events WHERE name IN ('list.filtered', 'cv.opened')")
            return cur.fetchone()["n"]

    before = n_events()
    got = [sa.get(f"/api/jobs/{j}/ranked", params={"min_score": i % 7}, headers=ip(33)).status_code for i in range(70)]
    assert set(got) == {200} and n_events() - before == 60  # still answered, but no event row past 60 a minute per IP


def test_export_views_are_limited(sa):
    codes = [sa.get("/api/telemetry/export?what=runs&format=json", headers=ip(34)).status_code for _ in range(61)]
    assert set(codes[:60]) == {200} and codes[60] == 429


# ---- M4: parser caps and the CV gate -----------------------------------------------------------------------------------
def _docx(xml: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_docx_bomb_is_refused_not_read():
    w = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    bomb = _docx(w + b"<w:p/>" * 4_000_000 + b"</w:body></w:document>")  # 24 MB of XML in a ~25 KB file
    assert len(bomb) < 200_000
    assert parse.parse_file("cv.docx", bomb).meta["unsupported"] == "too_complex"
    assert parse.screen("cv.docx", bomb) == parse.SKIP_REASONS["too_complex"]
    dtd = _docx(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>' + w + b"</w:body></w:document>")
    assert parse.parse_file("cv.docx", dtd).meta["unsupported"] == "unreadable"


def test_docx_member_is_read_with_a_bound(monkeypatch):
    w = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    doc = _docx(w + b"<w:p><w:r><w:t>Java developer 2019 experience</w:t></w:r></w:p>" * 50 + b"</w:body></w:document>")
    assert parse.parse_file("cv.docx", doc).lines
    monkeypatch.setattr(parse, "DOCX_XML_MAX", 1000)
    assert parse.parse_file("cv.docx", doc).meta["unsupported"] == "too_complex"


def test_pdf_page_cap_content_cap_and_time_limit():
    d = pymupdf.open()
    for i in range(45):
        d.new_page().insert_text((72, 100), f"Page {i + 1} Senior Java engineer, experience 2015-2024, skills Kafka")
    long_pdf = d.tobytes()
    doc = parse.parse_file("long.pdf", long_pdf)
    assert doc.pages == 45 and doc.meta["pages_read"] == parse.MAX_PAGES and max(ln.page for ln in doc.lines) == parse.MAX_PAGES
    assert parse.parse_file("long.pdf", long_pdf, seconds=-1).meta["unsupported"] == "too_slow"
    b = pymupdf.open()
    p = b.new_page()
    p.insert_text((72, 100), "Senior Java engineer")
    b.update_stream(p.get_contents()[0], b"q Q\n" * 2_600_000, compress=True)  # ~10 MB of drawing instructions, tiny on disk
    bomb = b.tobytes(deflate=True)
    assert len(bomb) < 1_000_000
    assert parse.parse_file("bomb.pdf", bomb).meta["unsupported"] == "too_complex"
    assert parse.screen("bomb.pdf", bomb) == parse.SKIP_REASONS["too_complex"]


GROCERIES = b"Milk\nEggs\nBread\n2 kg rice\nBananas\nFish sauce\nCoffee beans\nCall mom 0901 234 567\n"


def test_cv_gate_rule():
    assert parse.screen("groceries.txt", GROCERIES) == parse.NOT_A_CV
    assert parse.screen("notes.md", b"Meeting notes: ship the deck on Friday, ask about the budget.") == parse.NOT_A_CV
    assert parse.screen("fake.txt", b"\x00\x01\x02\xff\xfe binary" + bytes(range(256))) == parse.NOT_TEXT
    assert parse.screen("cv.txt", cv_text("g")) is None
    assert parse.screen("Kinh nghiem.txt", "Nguyễn Văn An\nKinh nghiệm: kỹ sư Java 2019 - 2024\nKỹ năng: Spring".encode()) is None
    assert parse.screen("photo.jpg", b"\xff\xd8\xff\xe0" + bytes(300)) is None  # other types: the pipeline's Band D row, as before
    scan = pymupdf.open()
    scan.new_page()
    assert parse.screen("scan.pdf", scan.tobytes()) is None  # no text: the needs-OCR row, as before


def test_upload_skips_files_that_are_not_cvs(sa):
    j = std_job(sa)
    r = sa.post(f"/api/jobs/{j}/cvs", files=[("files[]", ("groceries.txt", GROCERIES, "text/plain"))], headers=ip(40))
    assert r.status_code == 400
    assert r.json()["detail"]["skipped"] == [{"file": "groceries.txt", "reason": parse.NOT_A_CV}]
    r = sa.post(f"/api/jobs/{j}/cvs", files=[("files[]", ("groceries.txt", GROCERIES, "text/plain")),
                                             ("files[]", ("real.txt", cv_text("gate"), "text/plain"))], headers=ip(41))
    assert r.status_code == 202 and r.json()["skipped"] == [{"file": "groceries.txt", "reason": parse.NOT_A_CV}]


# ---- M5: Grafana's SQL role ------------------------------------------------------------------------------------------------
def test_definer_functions_and_grafana_role(sa):
    with sa.app_.state.db.tx(None) as cur:
        cur.execute("SELECT has_function_privilege('grafana_ro', 'candidate_submittals(bigint)', 'EXECUTE') AS g1,"
                    " has_function_privilege('grafana_ro', 'cancel_other_submittals(bigint,bigint)', 'EXECUTE') AS g2,"
                    " has_function_privilege('ats_app', 'candidate_submittals(bigint)', 'EXECUTE') AS a1,"
                    " has_function_privilege('ats_app', 'cancel_other_submittals(bigint,bigint)', 'EXECUTE') AS a2")
        p = cur.fetchone()
        cur.execute("SELECT rolconnlimit, rolconfig FROM pg_roles WHERE rolname='grafana_ro'")
        g = cur.fetchone()
    assert p == {"g1": False, "g2": False, "a1": True, "a2": True}
    assert g["rolconnlimit"] == 6 and "statement_timeout=5s" in g["rolconfig"] and "default_transaction_read_only=on" in g["rolconfig"]


# ---- lows: webhook key, dead mail, mocks ---------------------------------------------------------------------------------
def test_webhook_key_is_derived_never_a_constant(monkeypatch):
    k1 = outbox.secret()
    assert k1 != b"dev-only-secret" and k1 != security._key()
    monkeypatch.delenv("APP_SECRET_KEY")
    k2 = outbox.secret()
    assert k2 != k1 and k2 != b"dev-only-secret" and outbox.verify(b"{}", outbox.sign(b"{}"))


def test_dead_review_mail_keeps_no_key(sa):
    with sa.app_.state.db.tx() as cur:
        outbox.enqueue(cur, "review_link", "MailPort", {"link_id": 0, "url": "https://x/g/KEYKEYKEYKEY", "body": "k", "html": "k", "view": "v"},
                       "dead-mail-test")
        cur.execute("UPDATE outbox SET status='dead' WHERE idempotency_key='dead-mail-test' RETURNING id, payload")
        row = cur.fetchone()
        assert set(row["payload"]) >= {"view"} and not {"url", "body", "html"} & set(row["payload"])
        assert outbox.retry_dead(cur, row["id"])
        cur.execute("SELECT status, last_error FROM outbox WHERE id=%s", (row["id"],))
        assert cur.fetchone() == {"status": "dead", "last_error": "link key removed: reissue the link"}


def test_mock_state_is_bounded_and_reset_clears_it(sa, hcm):
    import adapters.bench_erp as erp
    import adapters.matrix_approval as mx
    import adapters.vn_paysync as pay

    mock = FastAPI()
    mock.include_router(mx.build({})["router"])
    c = TestClient(mock)
    mx.clear()
    for i in range(50):
        assert c.get(f"/mock/matrix-approval/r{i}").status_code == 200
    assert len(mx.REQS) == 0  # a read stores nothing
    assert c.post("/mock/matrix-approval/r1/approve", json={}).status_code == 400
    assert c.post("/mock/matrix-approval/r1/approve", json={"approver": "branch_manager"}).json()["branch_manager"] == "approved"
    pay.STATE["locked"] = True
    assert {"vn_paysync", "matrix_approval"} <= set(hcm.app_.state.ports.loaded) and "bench_erp" in sa.app_.state.ports.loaded
    hcm.post("/api/admin/reset?wait=1")
    assert pay.STATE["locked"] is False and not mx.REQS
    erp.State.now_override = erp.now_ict()
    erp.State.seen["x"] = None
    sa.post("/api/admin/reset?wait=1")
    assert not erp.State.seen and erp.State.now_override is None


def test_erase_takes_typed_words_about_the_person(sa):
    from ats_core.erasure import REMOVED_TEXT

    j = std_job(sa)
    row = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][-1]
    said = "Pham Thi Erased is great, call her at home"
    assert sa.post(f"/api/cvs/{row['cv_id']}/override", json={"job_id": j, "band": "C", "reason": said}, headers=ip(50)).status_code == 200
    with sa.app_.state.db.tx() as cur:
        cur.execute("UPDATE cv_documents SET flags=flags || '[\"prompt_injection\"]'::jsonb WHERE id=%s", (row["cv_id"],))
    scope = sa.get(f"/api/cvs/{row['cv_id']}").json()["integrity"]["review_scope"]
    assert sa.post(f"/api/cvs/{row['cv_id']}/integrity/review", json={"decision": "cleared", "note": said, "review_scope": scope}, headers=ip(50)).status_code == 200
    assert sa.post(f"/api/candidates/{row['candidate_id']}/erase", json={}, headers=ip(50)).status_code == 200
    with sa.app_.state.db.tx() as cur:
        cur.execute("SELECT reason FROM overrides WHERE cv_id=%s", (row["cv_id"],))
        assert {r["reason"] for r in cur.fetchall()} == {REMOVED_TEXT}
        cur.execute("SELECT note FROM integrity_reviews WHERE cv_id=%s", (row["cv_id"],))
        assert {r["note"] for r in cur.fetchall()} == {None}
        cur.execute("SELECT props, summary FROM events WHERE cv_id=%s AND name='band.overridden'", (row["cv_id"],))
        ev = cur.fetchall()
    assert ev and "Erased" not in json.dumps(ev) and all("reason" not in e["props"] for e in ev)
