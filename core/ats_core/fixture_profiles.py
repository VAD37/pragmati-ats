"""Select a synthetic fixture deck for an isolated demo database."""
from __future__ import annotations

import json
import os

from ats_core.config import Tenant, fixtures_dir


def selected_profile(tenant: Tenant) -> dict | None:
    """An unset profile keeps the showcase deployment on its original fixtures."""
    name = os.environ.get("ATS_FIXTURE_PROFILE", "showcase")
    if name == "showcase":
        return None
    if name not in ("clean", "integrity", "operational"):
        raise ValueError(f"Unknown ATS_FIXTURE_PROFILE: {name}")
    path = fixtures_dir() / "profiles" / f"{tenant.name}.json"
    return json.loads(path.read_text(encoding="utf-8"))[name]


def select_items(tenant: Tenant, job_id: str, source: str, items: list[dict]) -> list[dict]:
    profile = selected_profile(tenant)
    if profile is None:
        return items
    keys = profile["sources"].get(source, {}).get(job_id, [])
    by_key = {item["key"]: item for item in items}
    return [by_key[key] for key in keys]
