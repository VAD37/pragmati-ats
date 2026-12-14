import os
import uuid
from pathlib import Path

import psycopg
import pytest
import yaml
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
BASE = os.environ.get("DATABASE_URL", "postgresql://postgres:test@localhost:55432/postgres")
os.environ.setdefault("ATS_AI", "mock")
os.environ["ATS_OUTBOX_LOOP"] = "0"
os.environ["APP_SECRET_KEY"] = "test-secret"
os.environ["ATS_OPS_CODE"] = "test-ops"
os.environ["AI_BUDGET_USD"] = "100"
os.environ.setdefault("ATS_SECOND_PASS_SYNC", "1")  # the shortlist second check runs inline: a link right after a shortlist never races it


def tenant_by_mode(mode: str) -> str:
    for p in sorted((ROOT / "tenants").glob("*.yaml")):
        if yaml.safe_load(p.read_text())["tenant_mode"] == mode:
            return p.stem
    raise RuntimeError(mode)


def make_client(mode: str):
    from ats_core.app import create_app
    from ats_core.config import load_tenant

    name = f"ats_t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(BASE, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    url = BASE.rsplit("/", 1)[0] + "/" + name
    tenant = load_tenant(tenant_by_mode(mode))
    app = create_app(tenant, url)
    return app, url, name


def signed(role: str) -> str:
    from ats_core.security import sign_role
    return sign_role(role)


def as_role(c, role: str):
    c.cookies.set("ats_role", signed(role))
    return c


def drop(name):
    with psycopg.connect(BASE, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="module")
def sa():
    app, _url, name = make_client("standalone")
    with TestClient(app) as c:
        as_role(c, "fde")
        c.post("/api/admin/reset?wait=1")
        c.app_ = app
        yield c
    drop(name)


@pytest.fixture(scope="module")
def hcm():
    app, _url, name = make_client("with_hcm")
    with TestClient(app) as c:
        as_role(c, "fde")
        c.post("/api/admin/reset?wait=1")
        c.app_ = app
        yield c
    drop(name)


def wait_run(c, rid, tries=100):
    import time
    for _ in range(tries):
        r = c.get(f"/api/runs/{rid}").json()
        if r["status"] in ("done", "partial"):
            return r
        time.sleep(0.1)
    raise AssertionError("run did not finish")


def cv_text(tag: str) -> bytes:
    return (f"Test Person {tag}\nSenior Backend Engineer\nExperience\nSenior Java Developer, Acme Co, 2015 - 2024\n"
            f"Built Spring Boot microservices with Kafka and PostgreSQL on Docker {tag}\nSkills: Java, Spring Boot, Kafka, PostgreSQL, Docker\n"
            f"Email: person.{tag}@example.com\nPhone: +84 912 345 678\n").encode()
