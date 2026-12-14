"""AnthropicAI request errors: 400 is never retried; timeout, 429, 5xx and 529 retry once, then fall back."""

import sys

import anthropic
import httpx
import pytest
from ats_core.pipeline import AIError, AITimeout, Criteria, mask, parse_file
from ats_core.pipeline.extract import AIRejected, AnthropicAI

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
