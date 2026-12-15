import importlib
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


# ---- what the guest strip and the send dialog promise, against the raw payload and mail (walk 4, 15 Dec) -------------------------
# Carbon's strip: "Legal Name, CCCD & Compensation Masked per Decree 13"; the send dialog: "Hidden from reviewer: Name, ID, contact,
# salary". Both hold on a named link too (guest.show_names false): the test reads the bytes a reviewer gets, not the page.
def _raw_secrets(c, cv_ids: list[int]) -> tuple[list[str], list[str]]:
    """(names, other secrets) the stored CVs hold: display name and parsed names; emails, phones, ids and pay amounts in the raw lines."""
    import re

    m = importlib.import_module("ats_core.pipeline.mask")  # the package exports a function named mask

    names, found = [], set()
    with c.app_.state.db.tx(None) as cur:
        cur.execute("SELECT display_name, parsed_meta FROM cv_documents WHERE id = ANY(%s)", (cv_ids,))
        for r in cur.fetchall():
            names += guestmod.person_names(r)
        cur.execute("SELECT raw_text FROM cv_lines WHERE cv_id = ANY(%s)", (cv_ids,))
        for r in cur.fetchall():
            t = m.normalise(r["raw_text"] or "")
            for pat in (m.EMAIL, m.PHONE_VN, m.PHONE_INTL, m.ID_RUN, m.ID_SPACED_ZERO, m.PASSPORT, m.SALARY):
                found |= {x.group(0).strip() for x in pat.finditer(t) if len(re.sub(r"\D", "", x.group(0))) >= 4}
            for x in m.ID_SPACED_CTX.finditer(t):
                found.add(x.group(2))
    return names, sorted(found)


def _assert_clean(blob: str, names: list[str], secrets: list[str], where: str):
    import re

    from ats_core.pipeline.mask import NON_NAME, TOKEN_STOP
    _STOP = TOKEN_STOP | NON_NAME

    low = blob.lower()
    for n in names:
        assert n.lower() not in low, (where, n)
        for t in n.split():
            # `Thu` is also the weekday in the email's dates
            if len(t) >= 3 and t.lower() not in ("thu",) and t.lower() not in _STOP:
                hit = re.search(rf"(?<!\w){re.escape(t.lower())}(?!\w)", low)
                assert not hit, (where, t, low[max(0, hit.start() - 120):hit.end() + 40] if hit else "")
    for s in secrets:
        assert s not in blob, (where, s)


def _named_send(c, job, n):
    from conftest import as_role

    as_role(c, "fde" if job == "cb-cro" else "recruiter")  # cb-cro is a restricted tier: FDE may read it
    rows = [r for r in c.get(f"/api/jobs/{job}/ranked").json()["rows"] if not (r.get("lock") or {}).get("blocks")][:n]
    sl = c.post("/api/shortlists", json={"job_id": job, "cv_ids": [r["cv_id"] for r in rows]}).json()
    for why in sl["check"]["reasons"] if sl["check"]["status"] == "failed" else []:
        c.post(f"/api/cvs/{why['cv_id']}/integrity/review", json={"decision": "cleared", "note": "checked by hand"})
    h = {"origin": "https://demo.test", "host": "demo.test"}
    prev = c.post(f"/api/shortlists/{sl['id']}/mail-preview", json={"audience": "Risk Committee", "blind": False}, headers=h).json()
    r = c.post(f"/api/shortlists/{sl['id']}/links", headers=h, json={"expiry_hours": 72, "blind": False, "confirm_keyword_only": True, "confirm_unchecked": True,
                                                                    "recipients": [{"audience": "Risk Committee", "email": "risk.committee@carbonbank.example"}]})
    assert r.status_code == 200, r.text
    link = r.json()["links"][0]
    return rows, sl["id"], link, prev


def test_carbon_named_link_withholds_name_id_contact_salary(hcm):
    assert hcm.get("/api/tenant").json()["guest"]["show_names"] is False
    for job, n in (("cb-ccm", 4), ("cb-cro", 2)):  # cb-cro carries a CCCD line and a stated pay
        rows, sid, link, prev = _named_send(hcm, job, n)
        names, secrets = _raw_secrets(hcm, [r["cv_id"] for r in rows])
        assert secrets, "the fixture CVs hold contacts, ids or pay: the test must have something to look for"
        if job == "cb-cro":
            assert any("billion" in x.lower() for x in secrets), secrets  # the stated pay ("VND 4.2 billion per year") is looked for
        g = hcm.get(f"/api/guest/{link['token']}").json()
        assert g["scope"]["view"] == "named" and all("display_name" not in p for p in g["profiles"])
        # each profile against its own person's names (a common word in another CV, `Khoa học`, is not that person's name) and every secret
        cv_of = {i["ref"]: i["cv_id"] for i in hcm.get(f"/api/shortlists/{sid}").json()["items"]}
        for p in g["profiles"]:
            own, _ = _raw_secrets(hcm, [cv_of[p["ref"]]])
            _assert_clean(json.dumps(p, ensure_ascii=False), own, secrets, f"{job} guest {p['ref']}")
        _assert_clean(json.dumps({k: v for k, v in g.items() if k != "profiles"}, ensure_ascii=False), names, secrets, f"{job} guest top")
        mail = next(m for m in reversed(hcm.app_.state.ports.mail.sent) if m["audience"] == "Risk Committee")
        view = hcm.get(f"/api/shortlists/{sid}/links/{link['id']}/mail").json()
        for where, blob in (("mail", {k: mail.get(k) for k in ("subject", "body", "html", "text")}), ("preview", prev), ("view", view)):
            _assert_clean(json.dumps(blob, ensure_ascii=False), names, secrets, f"{job} {where}")
        assert all(f"{p['ref']} ·" in mail["body"] for p in g["profiles"] if not p.get("held"))


def test_carbon_named_link_scrubs_a_name_typed_in_free_text(hcm):
    rows = [r for r in hcm.get("/api/jobs/cb-ccm/ranked").json()["rows"] if not (r.get("lock") or {}).get("blocks")][5:7]
    name = rows[0]["display_name"]
    from conftest import as_role

    as_role(hcm, "recruiter")
    assert hcm.post(f"/api/cvs/{rows[0]['cv_id']}/override", json={"job_id": "cb-ccm", "band": "B", "reason": f"Spoke with {name} today"}).status_code == 200
    sl = hcm.post("/api/shortlists", json={"job_id": "cb-ccm", "cv_ids": [r["cv_id"] for r in rows]}).json()
    link = hcm.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 72, "blind": False, "confirm_keyword_only": True, "confirm_unchecked": True}).json()
    g = hcm.get(f"/api/guest/{link['token']}").json()
    p = g["profiles"][0]
    assert "[NAME]" in p["band_note"] and "Spoke with" in p["band_note"]
    _assert_clean(json.dumps(g, ensure_ascii=False), [name], [], "band note")


def test_silico_blind_payload_holds_no_contact_or_pay(sa):
    from conftest import as_role

    as_role(sa, "recruiter")
    job = first_job(sa)
    rows = [r for r in sa.get(f"/api/jobs/{job}/ranked").json()["rows"] if not (r.get("lock") or {}).get("blocks")][:4]
    sl = sa.post("/api/shortlists", json={"job_id": job, "cv_ids": [r["cv_id"] for r in rows]}).json()
    for why in sl["check"]["reasons"] if sl["check"]["status"] == "failed" else []:
        sa.post(f"/api/cvs/{why['cv_id']}/integrity/review", json={"decision": "cleared", "note": "checked by hand"})
    link = sa.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 72, "blind": False, "confirm_keyword_only": True, "confirm_unchecked": True}).json()
    assert link["blind"] is True
    _, secrets = _raw_secrets(sa, [r["cv_id"] for r in rows])
    g = sa.get(f"/api/guest/{link['token']}").json()
    cv_of = {i["ref"]: i["cv_id"] for i in sa.get(f"/api/shortlists/{sl['id']}").json()["items"]}
    for p in g["profiles"]:
        own, _ = _raw_secrets(sa, [cv_of[p["ref"]]])
        _assert_clean(json.dumps(p, ensure_ascii=False), own, secrets, f"silico guest {p['ref']}")
