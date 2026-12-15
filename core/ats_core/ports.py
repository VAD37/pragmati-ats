"""Ports (FEAT-07) and adapter loading. Core never imports adapters directly: importlib by name from tenant config."""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any, Protocol


class PositionBudgetPort(Protocol):
    def check(self, requisition_id: str, amount: float | None = None) -> dict:
        """{slots, slots_free, blocked, reason, currency?, max_offer?}. `max_offer`: the highest monthly offer the port accepts on this
        position, tolerance included; core shows it and never computes it (steps.offer_max)."""
        ...
    def bind(self, position_id: str, hire: dict) -> dict:
        """Optional. Bind a placed hire to its position (one slot), idempotent on hire["event_id"] (handoff.py)."""
        ...


class HireEventPort(Protocol):
    async def deliver(self, payload: bytes, headers: dict[str, str]) -> tuple[int, dict]: ...
    def held(self) -> dict | None:
        """Optional. A dict while the downstream system holds hire events (for example a payroll lock), else None."""
        ...
    # Optional, read by handoff.py: `name` (shown on the hand-off list), `wants` (key prefixes of optional facts it takes),
    # `lock_fault` + `locked()` + `set_lock(on)` (the Inspector's demo lock), `clear()` (demo reset).


class BenchSupplyPort(Protocol):
    def list_rolloffs(self) -> list[dict]: ...


class SupportPort(Protocol):
    """Where a human at the platform vendor hears about an incident or an allowance request. Called only through the outbox."""

    def open_ticket(self, kind: str, severity: str, summary: str) -> dict: ...  # {id, received_at, target_response_min, status}
    def post_update(self, ticket_id: str, note: str) -> dict: ...
    def close(self, ticket_id: str, note: str) -> dict: ...
    async def deliver(self, payload: bytes, headers: dict[str, str]) -> tuple[int, dict]: ...


class IntakePort(Protocol):
    """Where new applications arrive from (a job board feed). Returns the items of a job not yet ingested.

    Item: {key, file, received_at, source_label, data: bytes, display_name?}. `seen` holds the keys this deployment already took in."""

    def fetch_new(self, job_id: str, seen: frozenset[str] = frozenset()) -> list[dict]: ...


class JobSourcePort(Protocol):
    """Where open jobs already live (an HCM requisition list, an ERP demand list). Read-only: the ATS imports one as a draft.

    Item: {ref, title, unit, headcount, budget?, opened_at, hiring_manager?}. `get` adds `text` (the job description)."""

    def list_open(self) -> list[dict]: ...
    def get(self, ref: str) -> dict | None: ...


class CvSourcePort(Protocol):
    """An external place CVs wait in (agency portal, HR mailbox). Same item shape as IntakePort."""

    key: str
    label: str

    def items(self, job_id: str) -> list[dict]: ...
    def fetch_new(self, job_id: str, seen: frozenset[str] = frozenset()) -> list[dict]: ...


class MailPort(Protocol):
    """Where a review link goes to its reviewer. Called only through the outbox. The demo adapter records the message and sends nothing."""

    async def deliver(self, payload: bytes, headers: dict[str, str]) -> tuple[int, dict]: ...


@dataclass
class Ports:
    budget: Any = None
    hire: Any = None
    bench: Any = None
    support: Any = None
    intake: Any = None
    mail: Any = None
    job_source: Any = None
    cv_sources: list = field(default_factory=list)  # extra CvSourcePort adapters, in config order
    routers: list = field(default_factory=list)
    loaded: list[str] = field(default_factory=list)


PORT_ATTR = {"PositionBudgetPort": "budget", "HireEventPort": "hire", "BenchSupplyPort": "bench", "SupportPort": "support", "IntakePort": "intake",
             "MailPort": "mail", "JobSourcePort": "job_source"}


def port_by_name(ports: Ports, name: str):
    return getattr(ports, PORT_ATTR[name], None) if name in PORT_ATTR else None


def load_adapters(names: list[str], ctx: dict) -> Ports:
    ports = Ports()
    for n in names:
        mod = importlib.import_module(f"adapters.{n}")
        built = mod.build(ctx)
        for k, attr in PORT_ATTR.items():
            if built.get("ports", {}).get(k) is not None:
                setattr(ports, attr, built["ports"][k])
        ports.cv_sources += [p for p in built.get("ports", {}).get("CvSourcePorts") or [] if p is not None]
        if built.get("router") is not None:
            ports.routers.append(built["router"])
        ports.loaded.append(n)
    return ports
