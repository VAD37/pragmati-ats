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


def demo_pdfs(tenant: Tenant):
    """Only the ten built-in text samples have a corresponding typeset original."""
    from hashlib import sha256

    if os.environ.get("ATS_AUTH_MODE", "demo") != "demo":
        return
    root = fixtures_dir()
    for path in sorted((root / "legacy_pdf" / tenant.name).glob("*.pdf")):
        source = root / "cvs" / tenant.name / path.with_suffix(".txt").name
        if source.is_file():
            yield source.name, sha256(source.read_bytes()).hexdigest(), path


def sample_original(tenant: Tenant, filename: str, data: bytes) -> tuple[str, bytes]:
    """Match both name and exact sample bytes. Never change an uploaded file based on its name."""
    from hashlib import sha256

    if filename.endswith(".txt"):
        for name, digest, path in demo_pdfs(tenant):
            if name == filename and sha256(data).hexdigest() == digest:
                return path.name, path.read_bytes()
    return filename, data
