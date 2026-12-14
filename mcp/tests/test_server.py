import httpx
import pytest
import respx
import server

C, S = "https://ats-carbon.vad37.com", "https://ats-silico.vad37.com"
EV = [{"id": 1, "ts": "2026-12-14T07:00:00+00:00", "name": "ai.call", "level": "cost", "summary": "AI read cv-12: 3,210 tokens in", "cost_usd": 0.0041, "metric": "cost_per_cv_cold", "run_id": 3, "props": {}},
      {"id": 2, "ts": "2026-12-14T07:00:05+00:00", "name": "guardrail.shown", "level": "guard", "summary": "Privacy guard shown", "cost_usd": 0, "metric": "guardrail_catch_rate", "run_id": 3, "props": {}}]
RUNS = [{"id": 3, "job_id": "j1", "status": "done", "cvs": 6, "cost_usd": 0.021, "cache_hits": 2, "ai_calls": 4}]
CALLS = [{"id": 1, "run_id": 3, "cost_usd": 0.0041, "model": "m", "cache_hit": False}, {"id": 2, "run_id": 4, "cost_usd": 1.0}]


@pytest.fixture(autouse=True)
def api():
    server._cache.clear()
    with respx.mock(assert_all_called=False) as m:
        for base, on in ((C, True), (S, False)):
            def exp(request, on=on):
                w = request.url.params["what"]
                return httpx.Response(200, json={"events": EV, "runs": RUNS, "ai_calls": CALLS, "metrics": [{"ai_on": on, "cache_hit_rate": 0.5, "cost_per_cv_cold_usd": 0.004, "guardrail_catch_rate": 1.0, "budget": {"spent_usd": 0.02}}]}[w])
            m.get(base + "/api/telemetry/export").mock(side_effect=exp)
            m.get(base + "/api/telemetry/registry").mock(return_value=httpx.Response(200, json=[{"event": "ai.call"}]))
            m.get(base + "/api/core/manifest").mock(return_value=httpx.Response(200, json={"core_pct": 68}))
        yield m


async def test_list_deployments():
    out = await server.list_deployments()
    assert "carbon" in out and "AI on" in out and "AI off" in out


async def test_events_lines_and_filters():
    out = await server.list_events("carbon", level="guard")
    assert out.count("\n") == 0 and "Privacy guard shown" in out and "guard" in out
    out = await server.list_events("carbon", name="ai.call")
    assert "$0.0041" in out and "cost_per_cv_cold" in out and "14:00:00" in out
    assert (await server.list_events("carbon", limit=1)).count("\n") == 0


async def test_runs_and_run():
    assert (await server.list_runs("silico"))[0]["id"] == 3
    r = await server.get_run("carbon", 3)
    assert len(r["ai_calls"]) == 1 and r["ai_cost_usd"] == 0.0041 and len(r["events"]) == 2
    with pytest.raises(ValueError):
        await server.get_run("carbon", 99)


async def test_metrics_registry_core_compare():
    assert (await server.get_metrics("carbon"))["ai_on"] is True
    assert (await server.get_event_registry())[0]["event"] == "ai.call"
    assert (await server.get_shared_core("silico"))["core_pct"] == 68
    t = await server.compare_deployments()
    assert "ON" in t and "OFF" in t and "$0.0210" in t and "50%" in t


async def test_unknown_deployment():
    with pytest.raises(ValueError):
        await server.get_metrics("nope")


async def test_rate_limit():
    async def ok(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})
    app = server.RateLimit(ok, 2)
    codes = []
    for _ in range(3):
        async def send(msg, codes=codes):
            if msg["type"] == "http.response.start":
                codes.append(msg["status"])
        await app({"type": "http", "headers": [(b"cf-connecting-ip", b"1.2.3.4")]}, None, send)
    assert codes == [200, 200, 429]
