"""Dataclass <-> dict helpers tolerant of extra fields in pipeline dataclasses."""
from __future__ import annotations

import dataclasses
from typing import Any


def to_dict(o: Any) -> Any:
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return {f.name: to_dict(getattr(o, f.name)) for f in dataclasses.fields(o)}
    if isinstance(o, (list, tuple)):
        return [to_dict(x) for x in o]
    if isinstance(o, dict):
        return {k: to_dict(v) for k, v in o.items()}
    return o


def build(cls, d: dict, **over):
    names = {f.name for f in dataclasses.fields(cls)}
    return cls(**{k: v for k, v in {**d, **over}.items() if k in names})
