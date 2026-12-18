"""Reserve the run and tenant allowance before each billable screening attempt."""
from __future__ import annotations

import json
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import TYPE_CHECKING

from .allowance import provider_only
from .prices import price

if TYPE_CHECKING:
    from .config import Tenant
    from .db import DB

LIMIT_MICROUSD = 99_000
# Scope is installed by the engine only. Standalone benchmarks and probes have separate ledgers.
_current: ContextVar[tuple[DB, int | None, Tenant | None, bool] | None] = ContextVar("screening_run", default=None)


@dataclass(frozen=True)
class _MonthlyHold:
    amount: int
    key: str


class RunLimit(Exception):
    """No safe room for another attempt. Cache hits and rules-only scoring remain available."""


@contextmanager
def screening_run(db: DB, run_id: int | None, *, tenant: Tenant | None = None, credited: bool = False):
    token = _current.set((db, run_id, tenant, credited))
    try:
        yield
    finally:
        _current.reset(token)


def _microusd(model: str, inputs: int, outputs: int) -> int:
    pin, pout, _ = price(model)
    return int((Decimal(str(pin)) * inputs + Decimal(str(pout)) * outputs).to_integral_value(rounding=ROUND_CEILING))


def reserve(request: dict) -> int | _MonthlyHold:
    """Bound plain text, schema and instructions by UTF-8 bytes, plus provider framing headroom.
    No server tools, media, prompt caching or premium service tiers are requested by this adapter.
    """
    scope = _current.get()
    if scope is None:
        return 0
    db, run_id, tenant, credited = scope
    if run_id is None:
        raise RunLimit
    inputs = len(json.dumps(request, ensure_ascii=False).encode("utf-8")) + 2048
    if inputs > 100_000:
        raise RunLimit
    hold = _microusd(request["model"], inputs, request["max_tokens"])
    monthly_key = None
    with db.tx() as cur:
        if tenant is not None:
            from .allowance import reserve_screening

            monthly_key = reserve_screening(cur, tenant, credited, hold)
            if monthly_key is None:
                raise RunLimit
        if provider_only():
            # Keep the monthly ledger. Do not write the legacy per-run column with its 99000 CHECK.
            cur.execute("SELECT id FROM runs WHERE id=%s AND status='running' AND NOT screening_blocked FOR UPDATE", (run_id,))
            if cur.fetchone() is None:
                raise RunLimit
            return _MonthlyHold(hold, monthly_key) if monthly_key is not None else hold
        cur.execute(
            "UPDATE runs SET committed_microusd=committed_microusd+%s "
            "WHERE id=%s AND status='running' AND NOT screening_blocked AND committed_microusd<=%s",
            (hold, run_id, LIMIT_MICROUSD - hold),
        )
        if cur.rowcount != 1:
            raise RunLimit
    return _MonthlyHold(hold, monthly_key) if monthly_key is not None else hold


def settle(hold: int | _MonthlyHold, model: str, usage) -> None:
    """Release only confirmed unused room. Unknown outcomes (including timeouts) keep the entire hold."""
    scope = _current.get()
    if not hold or scope is None:
        return
    db, run_id, _, _ = scope
    used = _microusd(model, usage.input_tokens, usage.output_tokens)
    amount = hold.amount if isinstance(hold, _MonthlyHold) else hold
    with db.tx() as cur:
        if isinstance(hold, _MonthlyHold) and used >= 0:
            from .allowance import settle_screening

            settle_screening(cur, hold.key, amount, used)
        if not 0 <= used <= amount:
            # Unexpected provider accounting. Prevent any further dispatch in this run.
            cur.execute("UPDATE runs SET screening_blocked=true WHERE id=%s", (run_id,))
            return
        if provider_only():
            return
        cur.execute(
            "UPDATE runs SET committed_microusd=committed_microusd-%s WHERE id=%s",
            (amount - used, run_id),
        )
