"""The one price table. Estimate, ledgers (app + scripts/ai_ledger.py) and metrics all read it. Unknown model: fail closed."""
from __future__ import annotations

# USD per million tokens: (input, output, cache read). Source: Anthropic list prices (claude-api skill table, 2026-11-03).
# Haiku 5.5 prices apply to prompts up to 100K tokens; the 60k-char input cap keeps every call under that.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1.0, 5.0, 0.10),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 0.50),
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 1.0),
    "claude-fable-5": (10.0, 50.0, 1.0),
}
DEFAULT_MODEL = "claude-haiku-5-5"


class UnknownModel(ValueError):
    """The model has no price: no call is made, nothing is logged at someone else's price."""


def price(model: str | None) -> tuple[float, float, float]:
    if model not in PRICES:
        raise UnknownModel(f"model {model!r} has no price in ats_core/prices.py; refusing the call (add it with its list price first)")
    return PRICES[model]


def cost_usd(model: str, tokens_in: int, tokens_out: int, cache_read: int = 0) -> float:
    pin, pout, pcr = price(model)
    return round((tokens_in * pin + tokens_out * pout + cache_read * pcr) / 1_000_000, 6)
