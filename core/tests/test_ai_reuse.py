import json
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from threading import Barrier, Lock
from types import SimpleNamespace

from ats_core import second_pass
from ats_core.db import DB
from ats_core.engine import Engine, criteria_of
from ats_core.pipeline import AnthropicAI, MockAI, assess
from conftest import wait_run


class Provider:
    def __init__(self, *, confidence=0.9, out=200, pause=0):
        self.messages = self
        self.requests = []
        self.lock = Lock()
        self.confidence, self.out, self.pause = confidence, out, pause

    def create(self, **request):
        with self.lock:
            self.requests.append(request)
        time.sleep(self.pause)
        if request["system"].startswith("You turn a job description"):
            reply = {"title": "Backend Engineer", "role_family": "backend", "required_years": 4,
                     "must_haves": ["Java", "PostgreSQL"], "nice_to_haves": [], "skills": ["java"]}
        else:
            reply = {"cv_role_family": "backend", "relevant_years": 4, "years_line_ids": ["p1.L2"],
                     "confidence": self.confidence, "items": [], "fit": 80, "fit_reason": "Backend systems",
                     "fit_line_ids": ["p1.L3"]}
        return SimpleNamespace(stop_reason="end_turn", usage=SimpleNamespace(input_tokens=800, output_tokens=self.out),
                               content=[SimpleNamespace(type="text", text=json.dumps(reply))])


def candidate(tag="cache"):
    return (
        "Example Candidate\nSenior Backend Engineer\nExperience\nSenior Java Developer, Example Company, 2015 - 2024\n"
        f"Built Spring microservices with Kafka and PostgreSQL on Docker for {tag}\nSkills: Java, Spring Boot, Kafka, PostgreSQL, Docker\n"
        "Email: private@example.com\nPhone: +84 912 345 678\n"
    ).encode()


def test_reuse_across_concurrent_imports_and_fresh_engines(sa, monkeypatch, tmp_path):
    app = sa.app.state
    with app.db.tx() as cur:
        job = cur.execute("SELECT * FROM jobs WHERE id = 'si-java'").fetchone()
        duplicate_job = cur.execute(
            "INSERT INTO jobs(id, title, criteria) SELECT 'reuse-check-job', title, criteria FROM jobs WHERE id=%s RETURNING *",
            (job["id"],),
        ).fetchone()
    mock = Engine(app.tenant, app.db, MockAI(model=app.tenant.model))
    masked = mock._preview_doc("first.txt", candidate())
    crit = criteria_of(job["criteria"])
    assert not assess(masked, crit, mock.cache_context()).cache_hit

    provider = Provider(pause=0.05)
    real = Engine(app.tenant, app.db, AnthropicAI(model=app.tenant.model, client=provider), "anthropic")
    other_db = DB(app.db.url)
    try:
        other = Engine(app.tenant, other_db, AnthropicAI(model=app.tenant.model, client=provider), "anthropic")
        ready = Barrier(2)

        def screen(engine, filename, target):
            rid = engine.create_run(target["id"], [filename], emit_upload=False)
            engine.start_run(rid)
            ready.wait()
            cv_id = engine.ingest_cv(target, filename, candidate(), rid)
            engine.finish_run(rid)
            return cv_id

        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(screen, real, "first.txt", job)
            second = pool.submit(screen, other, "repeat.txt", duplicate_job)
            ids = [first.result(), second.result()]
        with app.db.tx() as cur:
            rows = cur.execute("SELECT cache_hit, billed FROM ai_calls WHERE cv_id=ANY(%s)", (ids,)).fetchall()
        assert len(provider.requests) == 1
        assert sorted((row["cache_hit"], row["billed"]) for row in rows) == [(False, True), (True, False)]
        assert "private@example.com" not in json.dumps(provider.requests)
        assert "Example Candidate" not in json.dumps(provider.requests)

        fresh = Engine(app.tenant, other_db, AnthropicAI(model=app.tenant.model, client=provider), "anthropic")
        assert assess(masked, crit, fresh.cache_context()).cache_hit
        assert len(provider.requests) == 1

        changed = deepcopy(job["criteria"])
        changed["required_years"] += 1
        assert not assess(masked, criteria_of(changed), fresh.cache_context()).cache_hit
        assert len(provider.requests) == 2

        source = Path(__file__).parents[1] / "ats_core" / "pipeline" / "prompts" / f"{fresh.tenant.prompt}.md"
        edited = tmp_path / source.name
        edited.write_text(source.read_text() + "\nObserve one additional instruction.\n")
        monkeypatch.setattr(import_module("ats_core.pipeline.assess"), "prompt_path", lambda _: edited)
        assert not assess(masked, crit, fresh.cache_context()).cache_hit
        assert len(provider.requests) == 3
        assert "Observe one additional instruction." in provider.requests[-1]["system"]
    finally:
        other_db.close()


def test_reset_replays_saved_answers_without_provider_requests(sa, monkeypatch):
    app = sa.app.state
    provider = Provider()
    client = AnthropicAI(model=app.tenant.model, client=provider)
    monkeypatch.setattr(app.engine, "ai", client)
    monkeypatch.setattr(app.engine, "ai_mode", "anthropic")
    monkeypatch.setenv("ATS_AUTOMATED_AI", "on")

    from ats_core.reset import cv_bytes

    with app.db.tx() as cur:
        job = cur.execute("SELECT * FROM jobs WHERE id='si-java'").fetchone()
    # A renamed private upload must not be mistaken for a built-in sample.
    private = app.engine.ingest_cv(job, "unlisted.txt", candidate("user upload"), ai=MockAI())
    with app.db.tx() as cur:
        user_keys = [row["cache_key"] for row in cur.execute(
            "SELECT cache_key FROM cv_assessment_cache WHERE cv_id=%s", (private,)).fetchall()]
    assert user_keys and all(app.engine.cache.get(k) for k in user_keys)

    def ingest():
        name = job["demo_batch"][0]
        rid = app.engine.create_run(job["id"], [name], emit_upload=False)
        app.engine.run_sync(rid, job, [(name, cv_bytes(app.tenant, name), None)])
        with app.db.tx() as cur:
            return cur.execute("SELECT cache_hit, billed FROM ai_calls WHERE run_id=%s", (rid,)).fetchone()

    assert ingest() == {"cache_hit": False, "billed": True}
    reset = sa.post("/api/admin/reset?wait=1")
    assert reset.status_code == 200 and len(provider.requests) == 1
    assert not any(app.engine.cache.get(k) for k in user_keys)
    assert ingest() == {"cache_hit": True, "billed": False}
    assert len(provider.requests) == 1


def test_unassessed_and_draft_replay_without_spending(sa):
    app = sa.app.state
    with app.db.tx() as cur:
        job = cur.execute("SELECT * FROM jobs WHERE id = 'si-java'").fetchone()
    provider = Provider(confidence=0.1)
    client = AnthropicAI(model=app.tenant.model, client=provider)
    first = Engine(app.tenant, app.db, client, "anthropic")
    masked = first._preview_doc("first.txt", candidate("unsure"))
    crit = criteria_of(job["criteria"])
    cold = assess(masked, crit, first.cache_context())
    assert cold.fallback_reason == "low_confidence" and cold.cost_usd > 0 and not cold.cache_hit
    fresh = Engine(app.tenant, app.db, client, "anthropic")
    replay = assess(masked, crit, fresh.cache_context())
    assert replay.fallback_reason == cold.fallback_reason and replay.cost_usd == 0 and replay.cache_hit
    assert len(provider.requests) == 1

    draft = "Database Migration Engineer\nRequirements:\n- Java\n- PostgreSQL"
    assert first.draft_job(draft)["cost_usd"] > 0
    assert fresh.draft_job(draft)["cached"] and len(provider.requests) == 2
    assert not fresh.draft_job(draft.replace("Migration", "Platform"))["cached"]
    assert len(provider.requests) == 3


def test_manual_second_check_only_and_budget(sa, monkeypatch):
    app = sa.app.state
    job_id = "si-java"
    model = app.tenant.second_pass["model"]
    provider = Provider(out=2800)
    monkeypatch.setattr(app.engine, "sp_ai", AnthropicAI(model=model, max_tokens=3000, client=provider))
    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")
    monkeypatch.setenv("ATS_MANUAL_SECOND_AI", "on")
    files = [("files", (f"live-{i}.txt", candidate(f"second-{i}"), "text/plain")) for i in range(4)]
    upload = sa.post(f"/api/jobs/{job_id}/cvs", files=files)
    run = wait_run(sa, upload.json()["run_id"])
    ids = [item["cv_id"] for item in run["items"]]
    assert len(ids) == 4 and all(ids)

    shortlist = sa.post("/api/shortlists", json={"job_id": job_id, "cv_ids": ids})
    assert shortlist.status_code < 300 and provider.requests == []
    route = f"/api/jobs/{job_id}/second-pass"
    dry = sa.post(route, json={"cv_ids": ids, "dry_run": True}).json()
    assert dry["cold"] == 4 and dry["estimate_usd"] > 0 and not dry["cache_only"]
    assert provider.requests == []

    result = sa.post(route, json={"cv_ids": ids})
    assert result.status_code == 202
    rid = result.json()["run_id"]
    wait_run(sa, rid)
    with app.db.tx() as cur:
        rows = cur.execute("SELECT status, fallback_reason FROM second_pass WHERE run_id=%s AND status<>'pending' ORDER BY id",
                           (rid,)).fetchall()
        budget = cur.execute("SELECT committed_microusd FROM runs WHERE id=%s", (rid,)).fetchone()
    assert len(provider.requests) == 2
    assert [r["status"] for r in rows] == ["done", "done", "unavailable", "unavailable"]
    assert all(r["fallback_reason"] == "budget" for r in rows[2:])
    assert budget["committed_microusd"] == 59_200
    assert all(req["max_tokens"] == 3000 for req in provider.requests)
    assert second_pass.provider_enabled("manual") and not second_pass.provider_enabled("shortlist")


    with app.db.tx() as cur:
        cur.execute("SELECT candidate_id FROM cv_documents WHERE id=%s", (ids[0],))
        cid = cur.fetchone()["candidate_id"]
        keys = [r["cache_key"] for r in cur.execute(
            "SELECT m.cache_key FROM cv_assessment_cache m JOIN cv_documents d ON d.id=m.cv_id WHERE d.candidate_id=%s",
            (cid,),
        ).fetchall()]
    assert len(set(keys)) >= 2 and all(app.engine.cache.get(key) for key in keys)
    # The current model configuration no longer identifies the earlier requests.
    monkeypatch.setattr(app.engine.sp_ai, "effort", "high")
    assert sa.post(f"/api/candidates/{cid}/erase", json={}).status_code == 200
    assert all(app.engine.cache.get(key) is None for key in keys)


def test_late_second_check_cannot_repopulate_erased_or_reset_data(sa, monkeypatch):
    from threading import Event

    app = sa.app.state
    entered, resume = Event(), Event()

    class SlowProvider(Provider):
        def create(self, **kw):
            entered.set()
            assert resume.wait(timeout=15)
            return super().create(**kw)

    monkeypatch.setenv("ATS_SECOND_PASS_SYNC", "0")
    monkeypatch.setenv("ATS_MANUAL_SECOND_AI", "on")
    model = app.tenant.second_pass["model"]
    monkeypatch.setattr(app.engine, "sp_ai", AnthropicAI(model=model, max_tokens=3000, client=SlowProvider()))
    upload = sa.post("/api/jobs/si-java/cvs", files={"files": ("late.txt", candidate("late reply"), "text/plain")})
    cv_id = wait_run(sa, upload.json()["run_id"])["items"][0]["cv_id"]
    with app.db.tx() as cur:
        cid = cur.execute("SELECT candidate_id FROM cv_documents WHERE id=%s", (cv_id,)).fetchone()["candidate_id"]
    erase = f"/api/candidates/{cid}/erase"
    result = sa.post("/api/jobs/si-java/second-pass", json={"cv_ids": [cv_id]})
    assert result.status_code == 202
    try:
        assert entered.wait(timeout=5)
        assert sa.post(erase, json={}).status_code == 409
        for url in ("/api/admin/reset", "/api/admin/reset?wait=1"):
            assert sa.post(url).status_code == 409
    finally:
        resume.set()
    assert wait_run(sa, result.json()["run_id"])["status"] == "done"
    with app.db.tx() as cur:
        keys = [r["cache_key"] for r in cur.execute(
            "SELECT cache_key FROM cv_assessment_cache WHERE cv_id=%s", (cv_id,)).fetchall()]
    assert keys and all(app.engine.cache.get(k) for k in keys)
    assert sa.post(erase, json={}).status_code == 200
    assert not any(app.engine.cache.get(k) for k in keys)
    with app.db.tx() as cur:
        assert not cur.execute("SELECT id FROM second_pass WHERE cv_id=%s AND reasons<>'[]'::jsonb", (cv_id,)).fetchall()
