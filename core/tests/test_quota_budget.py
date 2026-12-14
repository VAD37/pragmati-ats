"""App side of the spend guard: the per-tenant budget stops AI calls before the provider does, and the provider
usage-limit 400 (ai_quota) shows once in the Inspector as 'AI provider limit reached — keyword rules active'."""
from ats_core.pipeline.extract import AIQuota, MockAI
from conftest import as_role, cv_text, drop, make_client, wait_run
from fastapi.testclient import TestClient


class QuotaAI(MockAI):
    def assess(self, masked, crit, prompt_version):
        self.calls += 1
        raise AIQuota("400 usage limit")


def _upload(c, job_id, tag):
    r = c.post(f"/api/jobs/{job_id}/cvs", files=[("files[]", (f"{tag}.txt", cv_text(tag), "text/plain"))])
    assert r.status_code == 202
    return wait_run(c, r.json()["run_id"])


def _job(c):
    return next(j for j in c.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]


def test_quota_event_once_and_budget_hold():
    app, _url, name = make_client("standalone")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            eng = c.app.state.engine
            eng.ai = QuotaAI()
            j = _job(c)
            _upload(c, j, "q1")
            _upload(c, j, "q2")
            evs = c.get("/api/inspector/events").json()
            q = [e for e in evs if e["name"] == "ai.quota"]
            assert len(q) == 1 and q[0]["summary"] == "AI provider limit reached — keyword rules active" and q[0]["level"] == "warn"
            assert any(e["name"] == "ai.fallback" and "provider limit" in e["summary"] for e in evs)
            # budget hard stop: once spent >= cap, the AI is not even attempted
            eng.ai = ai = MockAI()
            eng.tenant.raw.setdefault("ai", {})["default_budget_usd"] = 0.0
            import os
            os.environ["AI_BUDGET_USD"] = "0"
            try:
                _upload(c, j, "q3")
            finally:
                os.environ["AI_BUDGET_USD"] = "100"
            assert ai.calls == 0
            assert any(e["name"] == "budget.held" for e in c.get("/api/inspector/events").json())
    finally:
        drop(name)
