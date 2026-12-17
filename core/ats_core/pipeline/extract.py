"""Fact extraction: AI port, mock, Anthropic implementation, cache, rules-only fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .. import run_budget
from ..prices import DEFAULT_MODEL, PRICES, UnknownModel, cost_usd, price  # noqa: F401  one price table
from . import rules
from .guard import cap_for_ai, scan_lines
from .mask import MaskedDoc
from .parse import Line

PROMPT_VERSION = "extract_v1"
PROMPT_PATH = Path(__file__).parent / "prompts" / "extract_v1.md"
FORBIDDEN_MODELS = {"claude-fable-5-2"}  # the labelling model never scores
MIN_FACTS = 3
MIN_CONFIDENCE = 0.5
AI_TIMEOUT_S = 20.0
KINDS = {"role", "skill", "cert", "language", "education", "assessment"}


class AITimeout(Exception):
    usage: dict | None = None


class AIError(Exception):
    usage: dict | None = None  # tokens the provider billed for a reply we then refused or could not use


class AIRefusal(AIError):
    """The model read the CV and refused to answer (stop_reason refusal). The CV itself caused it: never a degraded-mode fallback."""


class AIRejected(AIError):
    """HTTP 400: the request itself (or the account) is refused. Never retried; the message is logged without any CV text."""


class AIQuota(AIRejected):
    """The provider's usage / credit limit is reached (a 400 with 'usage limits'). The app persists a hold (degraded.py) and stops calling."""


class AINotAllowed(AIError):
    """ATS_AUTOMATED_AI=off and no human action triggered this call: the CV is scored by rules, nothing is sent."""


class NoAutomatedAI:
    """Stands in for the AI client on automated paths (reset, background work) when ATS_AUTOMATED_AI=off. Never sends anything."""

    def assess(self, masked, crit, prompt_version):
        raise AINotAllowed("automated AI is off")

    extract = assess

    def ping(self):
        raise AINotAllowed("automated AI is off")


log = logging.getLogger("ats.ai")
RETRY_BACKOFF_S = 1.5
FAULT_REASON = {"ai_timeout": "ai_timeout", "low_confidence": "low_confidence", "provider_limit": "ai_quota", "budget": "budget"}


@dataclass
class Fact:
    kind: str
    value: dict
    line_ids: list[str]


@dataclass
class Extraction:
    facts: list[Fact]
    role_family: str
    total_years: float
    screened_by: str  # "ai" | "rules_only" | "needs_person"
    confidence: float
    model: str | None
    prompt_version: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    cache_hit: bool = False
    latency_ms: int = 0
    fallback_reason: str | None = None


class AIPort(Protocol):
    def extract(self, masked: MaskedDoc, prompt_version: str) -> dict: ...  # E1 baseline (bench only)
    def assess(self, masked: MaskedDoc, crit, prompt_version: str) -> dict: ...  # the product call


class ExtractionCache(Protocol):
    def get(self, key: str) -> dict | None: ...
    def put(self, key: str, value: dict) -> None: ...


class DictCache:
    def __init__(self) -> None:
        self.d: dict[str, dict] = {}

    def get(self, key: str) -> dict | None:
        return self.d.get(key)

    def put(self, key: str, value: dict) -> None:
        self.d[key] = value


@dataclass
class PipelineCtx:
    ai: AIPort | None
    ai_enabled: bool
    fault: str | None  # None | "ai_timeout" | "low_confidence"
    cache: ExtractionCache = field(default_factory=DictCache)
    model: str = DEFAULT_MODEL
    prompt: str = "assess_v1"  # assess prompt version; assess_v2 also returns `fit`
    cache_scope: tuple[str, str, str] | None = None  # tenant, operation, provider
    effort: str = "low"
    max_tokens: int = 3000


def cache_key(masked: MaskedDoc, prompt_version: str, model: str) -> str:
    text = "\n".join(f"{ln.id}\t{ln.text}" for ln in masked.lines)
    return hashlib.sha256(f"{text}|{prompt_version}|{model}".encode()).hexdigest()


def prompt_doc(masked: MaskedDoc) -> MaskedDoc:
    """What the AI may see: no header/footer, no line that reads like an instruction."""
    bad = {f.line_id for f in scan_lines(masked.lines)}
    keep = [ln for ln in masked.lines if not ln.zone and ln.id not in bad]
    return cap_for_ai(MaskedDoc(lines=keep, counts=masked.counts, needs_ocr=masked.needs_ocr, pages=masked.pages))  # budget: 60k chars / 12 pages


def render_data(masked: MaskedDoc) -> str:
    rows = "\n".join(f"{ln.id}\t{ln.text}" for ln in masked.lines)
    return f"<cv_data>\n{rows}\n</cv_data>"


class MockAI:
    """Deterministic: rules-only extraction wearing the real model's JSON shape. Counts calls."""

    provider = "mock"  # stored on every ai_calls row: a mock call is never billed, whatever cost_usd it reports

    def __init__(self, confidence: float = 0.9, model: str = DEFAULT_MODEL) -> None:
        self.calls = 0
        self.seen: list[MaskedDoc] = []
        self.confidence = confidence
        self.model = model

    def ping(self) -> None:
        self.calls += 1

    def extract(self, masked: MaskedDoc, prompt_version: str) -> dict:
        self.calls += 1
        self.seen.append(masked)
        facts, fam, _ = rules.extract_rules(masked.lines)
        tin = sum(len(ln.text) for ln in masked.lines) // 4 + 400
        tout = 60 * len(facts)
        return {
            "facts": [{"kind": f["kind"], "value": dict(f["value"]), "line_ids": list(f["line_ids"])} for f in facts],
            "role_family": fam,
            "confidence": self.confidence,
            "usage": {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost_usd(self.model, tin, tout)},
        }

    def assess(self, masked: MaskedDoc, crit, prompt_version: str) -> dict:
        from .assess import rules_data

        self.calls += 1
        self.seen.append(masked)
        d = rules_data(masked.lines, crit)
        tin = sum(len(ln.text) for ln in masked.lines) // 4 + 600
        tout = 25 * len(d["items"]) + 40
        return {**d, "confidence": self.confidence, "usage": {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost_usd(self.model, tin, tout)}}

    def draft_criteria(self, cleaned: str) -> dict:
        """Deterministic job draft (the keyword draft in the model's JSON shape)."""
        from .jobdraft import keywords_draft

        self.calls += 1
        d = keywords_draft(cleaned)
        tin, tout = len(cleaned) // 4 + 300, 300
        return {**d, "usage": {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost_usd(self.model, tin, tout)}}


_FACT_FIELDS = ["name", "title", "org", "start", "end", "level", "status"]
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["facts", "role_family", "confidence"],
    "properties": {
        "role_family": {"type": "string", "enum": [f for f in rules.FAMILIES]},
        "confidence": {"type": "number"},
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["kind", "line_ids", *_FACT_FIELDS],
                "properties": {
                    "kind": {"type": "string", "enum": sorted(KINDS)},
                    "line_ids": {"type": "array", "items": {"type": "string"}},
                    **{k: {"type": "string"} for k in _FACT_FIELDS},
                },
            },
        },
    },
}


class AnthropicAI:
    """Real model. Returns facts with line ids; code (extract()) validates ids and copies text."""

    provider = "anthropic"  # ai_calls.provider: the only value that makes a row billed (migration 117)

    def __init__(self, model: str = DEFAULT_MODEL, client=None, timeout: float = AI_TIMEOUT_S, effort: str = "low", max_tokens: int = 3000) -> None:
        """`effort` goes to output_config.effort. No `thinking` field is ever sent: Sonnet 5.5 rejects disabled thinking with a 400."""
        if model in FORBIDDEN_MODELS:
            raise ValueError(f"{model} is the labelling model and may not score")
        price(model)  # fail closed: an unpriced model never calls the provider
        self.model = model
        self._client = client
        self.timeout = timeout
        self.effort = effort
        self.max_tokens = max_tokens

    def _c(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(timeout=self.timeout, max_retries=0)
        return self._client

    def _create(self, **kw):
        """One messages.create. 400 and other 4xx: AIRejected at once, no retry (the same request would fail again).
        Timeout, connection error, 429, 5xx, 529: one retry after a short backoff, then AITimeout / AIError."""
        import anthropic

        for attempt in (0, 1):
            try:
                hold = run_budget.reserve(kw)
                response = self._c().messages.create(**kw)
                if hold:
                    run_budget.settle(hold, kw["model"], response.usage)
                return response
            except anthropic.APITimeoutError as e:
                err: Exception = AITimeout(str(e))
            except anthropic.APIConnectionError as e:
                err = AIError(f"connection: {e}")
            except anthropic.APIStatusError as e:
                if e.status_code in (429, 529) or e.status_code >= 500:
                    err = AIError(f"{e.status_code} {e.message}")
                else:
                    log.error("ai request rejected: %s %s", e.status_code, str(e.message)[:300])
                    if e.status_code == 400 and re.search(r"usage limit|credit balance|spend limit", str(e.message), re.IGNORECASE):
                        raise AIQuota(f"{e.status_code} {e.message}") from e
                    raise AIRejected(f"{e.status_code} {e.message}") from e
            except anthropic.APIError as e:
                raise AIError(str(e)) from e
            if attempt == 0:
                time.sleep(RETRY_BACKOFF_S)
        raise err

    def ping(self) -> None:
        """Probe: one tiny request. Raises AIQuota / AIError while the provider is still refusing."""
        self._create(model=self.model, max_tokens=1, messages=[{"role": "user", "content": "ok"}])

    def extract(self, masked: MaskedDoc, prompt_version: str) -> dict:
        system = PROMPT_PATH.read_text(encoding="utf-8")
        resp = self._create(
            model=self.model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": render_data(masked)}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        )
        tin, tout = resp.usage.input_tokens, resp.usage.output_tokens
        usage = {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost_usd(self.model, tin, tout)}
        if resp.stop_reason == "refusal":
            err = AIRefusal("refusal")
            err.usage = usage  # billed: the caller logs it
            raise err
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            data = json.loads(text)
        except ValueError:
            return {"_partial": True, "usage": usage}
        facts = []
        for f in data.get("facts", []):
            value = {k: f[k] for k in _FACT_FIELDS if f.get(k)}
            if f.get("kind") == "education" and f.get("title"):
                value = {"level": f["title"]}
            facts.append({"kind": f.get("kind"), "value": value, "line_ids": f.get("line_ids", [])})
        return {"facts": facts, "role_family": data.get("role_family"), "confidence": data.get("confidence"), "usage": usage}


    def assess(self, masked: MaskedDoc, crit, prompt_version: str) -> dict:
        from .assess import prompt_path, render_user, schema_for

        resp = self._create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=prompt_path(prompt_version).read_text(encoding="utf-8"),
            messages=[{"role": "user", "content": render_user(masked, crit)}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema_for(prompt_version)}},
        )
        tin, tout = resp.usage.input_tokens, resp.usage.output_tokens
        usage = {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost_usd(self.model, tin, tout)}
        if resp.stop_reason == "refusal":
            err = AIRefusal("refusal")
            err.usage = usage  # billed: the caller logs it
            raise err
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            data = json.loads(text)
        except ValueError:
            return {"_partial": True, "usage": usage}
        return {**data, "usage": usage}

    def draft_criteria(self, cleaned: str) -> dict:
        """One small call: masked job text -> draft criteria JSON (jobdraft.DRAFT_SCHEMA)."""
        from .jobdraft import DRAFT_EFFORT, DRAFT_MAX_TOKENS, DRAFT_SCHEMA, DRAFT_SYSTEM, render_user

        resp = self._create(model=self.model, max_tokens=DRAFT_MAX_TOKENS, system=DRAFT_SYSTEM,
                            messages=[{"role": "user", "content": render_user(cleaned)}],
                            output_config={"effort": DRAFT_EFFORT, "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}})
        tin, tout = resp.usage.input_tokens, resp.usage.output_tokens
        usage = {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost_usd(self.model, tin, tout)}
        if resp.stop_reason == "refusal":
            err = AIRefusal("refusal")
            err.usage = usage
            raise err
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        try:
            data = json.loads(text)
        except ValueError:
            err = AIError("unparsable draft")
            err.usage = usage
            raise err from None
        return {**data, "usage": usage}


def _validate(raw: dict, ids: set[str]) -> tuple[list[Fact], str | None, float] | None:
    """Returns None for a partial/garbled reply. Drops facts citing unknown line ids."""
    if not isinstance(raw, dict) or raw.get("_partial") or not isinstance(raw.get("facts"), list):
        return None
    out: list[Fact] = []
    for f in raw["facts"]:
        if not isinstance(f, dict) or f.get("kind") not in KINDS or not isinstance(f.get("value"), dict):
            continue
        lids = f.get("line_ids")
        if not isinstance(lids, list) or not lids or any(not isinstance(i, str) or i not in ids for i in lids):
            continue
        out.append(Fact(f["kind"], dict(f["value"]), list(lids)))
    try:
        conf = float(raw.get("confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    return out, raw.get("role_family"), conf


def _billed(usage: dict | None) -> dict:
    """Tokens and cost the provider billed for a reply that fell back to rules (low confidence, partial, refusal): logged, never dropped."""
    u = usage or {}
    return {"tokens_in": int(u.get("tokens_in", 0)), "tokens_out": int(u.get("tokens_out", 0)), "cost_usd": float(u.get("cost_usd", 0.0))}


def _rules_only(masked: MaskedDoc, reason: str | None, t0: float, usage: dict | None = None, model: str | None = None) -> Extraction:
    facts, fam, years = rules.extract_rules(masked.lines)
    b = _billed(usage)
    return Extraction(
        facts=[Fact(f["kind"], f["value"], f["line_ids"]) for f in facts],
        role_family=fam, total_years=years, screened_by="rules_only", confidence=0.6 if facts else 0.0,
        model=model if b["cost_usd"] else None, prompt_version=PROMPT_VERSION, fallback_reason=reason,
        tokens_in=b["tokens_in"], tokens_out=b["tokens_out"], cost_usd=b["cost_usd"],
        latency_ms=int((time.monotonic() - t0) * 1000),
    )


def _from_payload(p: dict, hit: bool, t0: float) -> Extraction:
    facts = [Fact(f["kind"], f["value"], f["line_ids"]) for f in p["facts"]]
    return Extraction(
        facts=facts, role_family=p["role_family"], total_years=p["total_years"], screened_by="ai",
        confidence=p["confidence"], model=p["model"], prompt_version=PROMPT_VERSION,
        tokens_in=0 if hit else p["tokens_in"], tokens_out=0 if hit else p["tokens_out"],
        cost_usd=0.0 if hit else p["cost_usd"], cache_hit=hit, latency_ms=int((time.monotonic() - t0) * 1000),
    )


def extract(masked: MaskedDoc, ctx: PipelineCtx) -> Extraction:
    t0 = time.monotonic()
    if masked.needs_ocr or not any(ln.text.strip() for ln in masked.lines):
        return Extraction([], "other", 0.0, "needs_person", 0.0, None, PROMPT_VERSION, fallback_reason="no_text")
    if not ctx.ai_enabled or ctx.ai is None:
        return _rules_only(masked, "ai_off", t0)
    if ctx.fault in FAULT_REASON:
        return _rules_only(masked, FAULT_REASON[ctx.fault], t0)
    key = cache_key(masked, PROMPT_VERSION, ctx.model)
    cached = ctx.cache.get(key)
    if cached:
        return _from_payload(cached, True, t0)
    sent = prompt_doc(masked)
    try:
        raw = ctx.ai.extract(sent, PROMPT_VERSION)
    except AITimeout as e:
        return _rules_only(masked, "ai_timeout", t0, getattr(e, "usage", None), ctx.model)
    except AIQuota:
        return _rules_only(masked, "ai_quota", t0)
    except Exception as e:  # noqa: BLE001  AIError or anything the adapter leaks
        return _rules_only(masked, "ai_error", t0, getattr(e, "usage", None), ctx.model)
    bu = raw.get("usage") if isinstance(raw, dict) else None
    checked = _validate(raw, {ln.id for ln in sent.lines})
    if checked is None:
        return _rules_only(masked, "low_confidence", t0, bu, ctx.model)
    facts, fam, conf = checked
    if conf < MIN_CONFIDENCE or len(facts) < MIN_FACTS:
        return _rules_only(masked, "low_confidence", t0, bu, ctx.model)
    dicts = [{"kind": f.kind, "value": f.value, "line_ids": f.line_ids} for f in facts]
    rules.finalize_roles(dicts)
    roles = [d for d in dicts if d["kind"] == "role"]
    family = rules.norm_family(fam) if fam and rules.norm_family(fam) != "other" else rules.pick_family(dicts, masked.lines)
    u = raw.get("usage", {})
    payload = {
        "facts": dicts, "role_family": family, "total_years": rules.union_years(roles), "confidence": conf,
        "model": ctx.model, "tokens_in": int(u.get("tokens_in", 0)), "tokens_out": int(u.get("tokens_out", 0)),
        "cost_usd": float(u.get("cost_usd", 0.0)),
    }
    ctx.cache.put(key, payload)
    return _from_payload(payload, False, t0)


def line_map(lines: list[Line]) -> dict[str, Line]:
    return {ln.id: ln for ln in lines}
