"""Mock job-board feed behind IntakePort (both tenants). Serves fixtures/intake/<tenant>.json; files under fixtures/cvs/<tenant>/intake/.

No network. A real feed adapter would page through the board's API with a cursor; here `seen` (keys this deployment already took in)
plays the cursor, so a reset or an intake reset makes the feed fresh again.
"""
from __future__ import annotations

import json

from ats_core.config import fixtures_dir
from ats_core.fixture_profiles import select_items


class MockJobBoard:
    def __init__(self, tenant) -> None:
        self.tenant = tenant
        self.label = (tenant.get("intake") or {}).get("source_label") or "Job board feed (demo)"

    def _feed(self) -> list[dict]:
        p = fixtures_dir() / "intake" / f"{self.tenant.name}.json"
        return json.loads(p.read_text(encoding="utf-8")).get("items", []) if p.exists() else []

    def items(self, job_id: str) -> list[dict]:
        """Every feed item of the job, without file bytes (used to estimate and to record the fixture cache)."""
        items = [i for i in self._feed() if i.get("job_id") == job_id]
        return [{**i, "source_label": self.label} for i in select_items(self.tenant, job_id, "jobboard", items)]

    def fetch_new(self, job_id: str, seen: frozenset[str] = frozenset()) -> list[dict]:
        base = fixtures_dir() / "cvs" / self.tenant.name / "intake"
        out = []
        for i in self.items(job_id):
            if i["key"] in seen:
                continue
            p = base / i["file"]
            if not p.exists():
                continue
            out.append({**i, "data": p.read_bytes()})
        return out


def build(ctx: dict) -> dict:
    return {"ports": {"IntakePort": MockJobBoard(ctx["tenant"])}}
