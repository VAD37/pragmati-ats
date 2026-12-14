"""Ports (FEAT-07) and adapter loading. Core never imports adapters directly: importlib by name from tenant config."""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any, Protocol


class PositionBudgetPort(Protocol):
    def check(self, requisition_id: str, amount: float | None = None) -> dict: ...


class HireEventPort(Protocol):
    async def deliver(self, payload: bytes, headers: dict[str, str]) -> tuple[int, dict]: ...


class BenchSupplyPort(Protocol):
    def list_rolloffs(self) -> list[dict]: ...


@dataclass
class Ports:
    budget: Any = None
    hire: Any = None
    bench: Any = None
    routers: list = field(default_factory=list)
    loaded: list[str] = field(default_factory=list)


def load_adapters(names: list[str], ctx: dict) -> Ports:
    ports = Ports()
    for n in names:
        mod = importlib.import_module(f"adapters.{n}")
        built = mod.build(ctx)
        for k, attr in (("PositionBudgetPort", "budget"), ("HireEventPort", "hire"), ("BenchSupplyPort", "bench")):
            if built.get("ports", {}).get(k) is not None:
                setattr(ports, attr, built["ports"][k])
        if built.get("router") is not None:
            ports.routers.append(built["router"])
        ports.loaded.append(n)
    return ports
