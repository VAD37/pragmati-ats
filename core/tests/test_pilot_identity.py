"""Pilot product flow against a local, synthetic identity provider and disposable test databases."""
import json
import time
from contextlib import contextmanager
from uuid import UUID

import jwt
import pytest
from ats_core import identity, reset
from ats_core.config import load_tenant
from conftest import ROOT, cv_text, drop, make_client, tenant_by_mode, wait_run
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from test_flow import OK, clear_desk, shortlist

ORIGIN = "https://pilot.example"
ISSUER = "https://test-team.cloudflareaccess.com"


def person(n, role, **fields):
    return {"subject": str(UUID(int=n)), "email": f"user{n}@pilot.example", "role": role, **fields}


STAFF = person(1, "recruiter")
BRANCH = person(2, "guest", audience="Branch Manager")
RISK = person(3, "guest", audience="Risk Committee")


@pytest.fixture
def grants(monkeypatch, tmp_path):
    path = tmp_path / "grants.json"
    monkeypatch.setenv("ATS_AUTH_MODE", "pilot")
    monkeypatch.setenv("ATS_ACCESS_TEAM", "test-team")
    monkeypatch.setenv("ATS_ACCESS_AUD", "pilot-test")
    monkeypatch.setenv("ATS_PILOT_GRANTS_FILE", str(path))
    monkeypatch.setenv("PUBLIC_URL", ORIGIN)
    return path


@pytest.fixture
def sign_in(monkeypatch):
    # Only the network fetch is replaced. PyJWT still resolves the public JWK and validates each claim.
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: {"keys": [{**public, "kid": "local"}]})

    def login(c, grant):
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": ["pilot-test"], "iat": now, "nbf": now, "exp": now + 600,
                  "type": "app", "sub": grant["subject"], "email": grant["email"]}
        c.headers["Cf-Access-Jwt-Assertion"] = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "local"})

    return login


@contextmanager
def pilot_client(mode, grants, people, *, pods=None, seed=False):
    grants.write_text(json.dumps({"people": people, "pods": pods or []}))
    app, _, name = make_client(mode)
    try:
        with TestClient(app, headers={"Origin": ORIGIN}) as c:
            s = app.state
            if seed:
                reset.reset(s.db, s.engine, s.tenant, s.ports)
            c.app_ = app
            yield c
    finally:
        drop(name)


@pytest.mark.parametrize(("mode", "example"), [("with_hcm", "bank"), ("standalone", "standalone")])
def test_synthetic_deployment_examples(grants, mode, example):
    grants.write_bytes((ROOT / "deploy" / "pilot" / f"{example}.example.json").read_bytes())
    config = identity.configure(load_tenant(tenant_by_mode(mode)))
    assert config is not None and len(config.reviewers) == 2


def test_pilot_requires_complete_staff_and_reviewer_assignments(grants):
    tenant = load_tenant(tenant_by_mode("with_hcm"))
    for rows in [None, [], [STAFF, BRANCH], [STAFF, BRANCH, RISK, RISK], [STAFF | {"pod": "x"}, BRANCH, RISK]]:
        if rows is not None:
            grants.write_text(json.dumps({"people": rows}))
        with pytest.raises(RuntimeError):
            identity.configure(tenant)


def test_pilot_shortlist_and_two_named_approvals(grants, sign_in):
    ops = person(7, "fde")
    with pilot_client("with_hcm", grants, [STAFF, BRANCH, RISK, ops], seed=True) as c:
        clear_desk(c)
        assert c.get("/api/health").json() == {"ok": True}
        assert c.get("/api/session").status_code == 401
        sign_in(c, STAFF)
        session = c.get("/api/session")
        assert session.json() == {"pilot": True, "role": "recruiter", "roles": ["recruiter"], "ops_roles": []}
        assert "set-cookie" not in session.headers
        assert c.post("/api/session", json={"role": "recruiter"}).status_code == 403
        cfg = c.get("/api/tenant").json()
        receivers = cfg["guest"]["reviewers"]
        assert cfg["pilot"] and [r["email"] for r in receivers] == [BRANCH["email"], RISK["email"]]
        sl, _ = shortlist(c, "cb-ccm", 1)
        path = f"/api/shortlists/{sl['id']}"
        assert c.post(path + "/links", json=OK).status_code == 403
        result = c.post(path + "/links", json={**OK, "recipients": receivers})
        assert result.status_code == 200, result.text
        links = result.json()["links"]
        for who, link in zip((BRANCH, RISK), links, strict=True):
            sign_in(c, who)
            assert c.get("/api/session").json()["role"] == "guest"
            assert c.get("/api/tenant").json()["guest"]["reviewers"] == []
            assert c.get("/api/jobs").status_code == 403
            guest = f"/api/guest/{link['token']}"
            packet = c.get(guest)
            assert packet.status_code == 200 and packet.json()["audience"] == who["audience"]
            assert "pilot.example" not in packet.text
            answer = {"ref": packet.json()["profiles"][0]["ref"], "action": "Approve Candidate"}
            assert c.post(guest + "/answer", json=answer).status_code == 200
        sign_in(c, STAFF)
        assert c.get(path).json()["items"][0]["decided"]
        sign_in(c, ops)
        assert c.post("/api/inspector/kill", json={"ai_on": False}).json() == {"ai_on": False}
        assert c.post("/api/inspector/kill", json={"ai_on": True}).status_code == 403
        with c.app_.state.db.tx() as cur:
            cur.execute("SELECT name, actor_subject::text AS subject FROM events"
                        " WHERE name IN ('guest.link_sent', 'guest.answered') AND actor_subject IS NOT NULL ORDER BY id")
            assert [row["subject"] for row in cur.fetchall()] == [p["subject"] for p in (STAFF, BRANCH, RISK)]
            cur.execute("SELECT actor_subject::text AS subject FROM link_access WHERE kind='answer' ORDER BY id")
            assert [row["subject"] for row in cur.fetchall()] == [BRANCH["subject"], RISK["subject"]]


def test_assigned_pod_drives_sessions_and_cached_job_lists(grants, sign_in):
    leads = [person(4, "recruiter", pod="pod-us"), person(5, "recruiter", pod="pod-eu")]
    pods = [{"id": p["pod"], "name": p["pod"], "client_name": f"Client {i}"} for i, p in enumerate(leads)]
    reviewers = [person(6 + i, "guest", audience="Client lead", pod=p["id"]) for i, p in enumerate(pods)]
    with pilot_client("standalone", grants, [*leads, *reviewers], pods=pods) as c:
        for lead, reviewer in zip(leads, reviewers, strict=True):
            sign_in(c, lead)
            session = c.get("/api/session").json()
            assert [p["id"] for p in session["pods"]] == [session["pod"]] == [lead["pod"]]
            recipients = c.get("/api/tenant").json()["guest"]["reviewers"]
            assert recipients == [{"audience": "Client lead", "email": reviewer["email"]}]
            assert c.get("/api/jobs").json() == []
            job = {"title": f"Engineer {lead['pod']}", "criteria": {"must_haves": [{"text": "Python"}]}}
            r = c.post("/api/jobs", json=job)
            assert r.status_code == 201, r.text
            job_id = r.json()["id"]
            upload = c.post(f"/api/jobs/{job_id}/cvs", files=[("files[]", ("cv.txt", cv_text(lead["pod"])))])
            assert upload.status_code == 202, upload.text
            wait_run(c, upload.json()["run_id"])
            sl, _ = shortlist(c, job_id, 1)
            sent = c.post(f"/api/shortlists/{sl['id']}/links", json={**OK, "recipients": recipients})
            assert sent.status_code == 200, sent.text
            sign_in(c, reviewer)
            guest = c.get("/api/guest/" + sent.json()["links"][0]["token"])
            assert guest.status_code == 200 and guest.json()["job_title"] == job["title"]
        for lead in leads:
            sign_in(c, lead)
            rows = c.get("/api/jobs").json()
            assert len(rows) == 1 and rows[0]["pod_id"] == lead["pod"]
