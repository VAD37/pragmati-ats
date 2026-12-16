"""Pilot product flow against a local, synthetic identity provider and disposable test databases."""
import json
import time
from contextlib import contextmanager
from uuid import UUID

import jwt
import pytest
from ats_core import identity, reset
from ats_core.config import load_tenant
from conftest import drop, make_client, tenant_by_mode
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
def pilot_client(mode, grants, people):
    grants.write_text(json.dumps(people))
    app, _, name = make_client(mode)
    try:
        with TestClient(app, headers={"Origin": ORIGIN}) as c:
            s = app.state
            reset.reset(s.db, s.engine, s.tenant, s.ports)
            c.app_ = app
            yield c
    finally:
        drop(name)


def test_pilot_requires_complete_staff_and_reviewer_assignments(grants):
    tenant = load_tenant(tenant_by_mode("with_hcm"))
    for rows in [None, [], [STAFF, BRANCH], [STAFF, BRANCH, RISK, RISK], [STAFF | {"pod": "x"}, BRANCH, RISK]]:
        if rows is not None:
            grants.write_text(json.dumps(rows))
        with pytest.raises(RuntimeError):
            identity.configure(tenant)


def test_pilot_shortlist_and_two_named_approvals(grants, sign_in):
    with pilot_client("with_hcm", grants, [STAFF, BRANCH, RISK]) as c:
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
        with c.app_.state.db.tx() as cur:
            cur.execute("SELECT name, actor_subject::text AS subject FROM events"
                        " WHERE name IN ('guest.link_sent', 'guest.answered') AND actor_subject IS NOT NULL ORDER BY id")
            assert [row["subject"] for row in cur.fetchall()] == [p["subject"] for p in (STAFF, BRANCH, RISK)]
            cur.execute("SELECT actor_subject::text AS subject FROM link_access WHERE kind='answer' ORDER BY id")
            assert [row["subject"] for row in cur.fetchall()] == [BRANCH["subject"], RISK["subject"]]


def test_assigned_pod_drives_sessions_and_cached_job_lists(grants, sign_in):
    leads = [person(4, "pod_lead", pod="pod-us"), person(5, "pod_lead", pod="pod-eu")]
    with pilot_client("standalone", grants, [*leads, person(6, "guest", audience="Client lead")]) as c:
        for lead in leads:
            sign_in(c, lead)
            session = c.get("/api/session").json()
            assert [p["id"] for p in session["pods"]] == [session["pod"]] == [lead["pod"]]
            rows = c.get("/api/jobs").json()
            assert rows and {job["pod_id"] for job in rows} == {lead["pod"]}
