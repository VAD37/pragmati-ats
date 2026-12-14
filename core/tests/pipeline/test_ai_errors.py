"""AnthropicAI request errors: 400 is never retried; timeout, 429, 5xx and 529 retry once, then fall back."""

import sys

import anthropic
import httpx
import pytest
from ats_core.pipeline import AIError, AITimeout, Criteria, mask, parse_file
from ats_core.pipeline.extract import AIQuota, AIRejected, AnthropicAI

REQ = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def status_err(code: int):
    resp = httpx.Response(code, request=REQ, json={"error": {"type": "x", "message": "boom"}})
    cls = {400: anthropic.BadRequestError, 429: anthropic.RateLimitError}.get(code, anthropic.APIStatusError)
    return cls("boom", response=resp, body=None)


class Fake:
    def __init__(self, errors):
        self.errors, self.calls = list(errors), 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        raise self.errors.pop(0)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(sys.modules["ats_core.pipeline.extract"], "RETRY_BACKOFF_S", 0)


def test_400_no_retry():
    fake = Fake([status_err(400), status_err(400)])
    ai = AnthropicAI(client=fake)
    m = mask(parse_file("cv.txt", b"Backend engineer, Python\n"))
    crit = Criteria(title="Dev", role_family="backend", required_years=2, must_haves=[{"text": "Python"}], nice_to_haves=[], skills=[])
    with pytest.raises(AIRejected):
        ai.assess(m, crit, "assess_v1")
    assert fake.calls == 1


@pytest.mark.parametrize("err,exc", [
    (status_err(429), AIError), (status_err(529), AIError), (status_err(500), AIError),
    (anthropic.APITimeoutError(request=REQ), AITimeout), (anthropic.APIConnectionError(request=REQ), AIError)])
def test_transient_retries_once_then_raises(err, exc):
    fake = Fake([err, err])
    ai = AnthropicAI(client=fake)
    with pytest.raises(exc):
        ai._create(model="m", max_tokens=1, messages=[])
    assert fake.calls == 2


QUOTA = "You have reached your specified API usage limits. You will regain access on 2027-01-01 at 00:00 UTC."


def test_quota_400_is_distinct_and_trips_breaker(monkeypatch):
    mod = sys.modules["ats_core.pipeline.extract"]
    monkeypatch.setattr(mod, "_quota_until", 0.0)
    resp = httpx.Response(400, request=REQ, json={"error": {"type": "invalid_request_error", "message": QUOTA}})
    fake = Fake([anthropic.BadRequestError(QUOTA, response=resp, body=None)])
    ai = AnthropicAI(client=fake)
    with pytest.raises(AIQuota):
        ai._create(model="m", max_tokens=1, messages=[])
    for _ in range(5):  # breaker open: no further calls reach the client
        with pytest.raises(AIQuota):
            ai._create(model="m", max_tokens=1, messages=[])
    assert fake.calls == 1


def test_assess_maps_quota_to_ai_quota(monkeypatch):
    from ats_core.pipeline import PipelineCtx, assess
    from ats_core.pipeline.extract import DictCache

    mod = sys.modules["ats_core.pipeline.extract"]
    monkeypatch.setattr(mod, "_quota_until", 0.0)
    resp = httpx.Response(400, request=REQ, json={"error": {"type": "invalid_request_error", "message": QUOTA}})
    ai = AnthropicAI(client=Fake([anthropic.BadRequestError(QUOTA, response=resp, body=None)]))
    ctx = PipelineCtx(ai=ai, ai_enabled=True, fault=None, cache=DictCache())
    m = mask(parse_file("cv.txt", b"Backend engineer, Python, 5 years\n"))
    crit = Criteria(title="Dev", role_family="backend", required_years=2, must_haves=[{"text": "Python"}], nice_to_haves=[], skills=[])
    a = assess(m, crit, ctx)
    assert a.fallback_reason == "ai_quota" and a.screened_by == "rules_only"
