"""Reserve before each billable screening attempt. One database row serializes all workers for a run."""
from __future__ import annotations

import json
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import ROUND_CEILING, Decimal
from typing import TYPE_CHECKING

from .prices import price

if TYPE_CHECKING:
    from .db import DB

LIMIT_MICROUSD = 99_000
# Scope is installed by the engine only. Standalone benchmarks and probes have separate ledgers.
_current: ContextVar[tuple[DB, int | None] | None] = ContextVar("screening_run", default=None)


class RunLimit(Exception):
    """No safe room for another attempt. Cache hits and rules-only scoring remain available."""


@contextmanager
def screening_run(db: DB, run_id: int | None):
    token = _current.set((db, run_id))
    try:
        yield
    finally:
        _current.reset(token)


def _microusd(model: str, inputs: int, outputs: int) -> int:
    pin, pout, _ = price(model)
    return int((Decimal(str(pin)) * inputs + Decimal(str(pout)) * outputs).to_integral_value(rounding=ROUND_CEILING))


def reserve(request: dict) -> int:
    """Bound plain text, schema and instructions by UTF-8 bytes, plus provider framing headroom.
    No server tools, media, prompt caching or premium service tiers are requested by this adapter.
    """
    scope = _current.get()
    if scope is None:
        return 0
    db, run_id = scope
    if run_id is None:
        raise RunLimit
    inputs = len(json.dumps(request, ensure_ascii=False).encode("utf-8")) + 2048
    if inputs > 100_000:
        raise RunLimit
    hold = _microusd(request["model"], inputs, request["max_tokens"])
    with db.tx() as cur:
        cur.execute(
            "UPDATE runs SET committed_microusd=committed_microusd+%s "
            "WHERE id=%s AND status='running' AND NOT screening_blocked AND committed_microusd<=%s",
            (hold, run_id, LIMIT_MICROUSD - hold),
        )
        if cur.rowcount != 1:
            raise RunLimit
    return hold


def settle(hold: int, model: str, usage) -> None:
    """Release only confirmed unused room. Unknown outcomes (including timeouts) keep the entire hold."""
    scope = _current.get()
    if not hold or scope is None:
        return
    db, run_id = scope
    used = _microusd(model, usage.input_tokens, usage.output_tokens)
    with db.tx() as cur:
        if not 0 <= used <= hold:
            # Unexpected provider accounting. Prevent any further dispatch in this run.
            cur.execute("UPDATE runs SET screening_blocked=true WHERE id=%s", (run_id,))
            return
        cur.execute(
            "UPDATE runs SET committed_microusd=committed_microusd-%s WHERE id=%s",
            (hold - used, run_id),
        )
