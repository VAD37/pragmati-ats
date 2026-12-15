"""PeopleCore open requisitions behind JobSourcePort (HCM tenant). Serves fixtures/job_source/<tenant>.json; no network.

A real adapter would read PeopleCore's open requisitions (title, unit, headcount, position budget, JD) for the recruiter's org scope."""
from __future__ import annotations

import json

from ats_core.config import fixtures_dir


class FixtureJobSource:
    def __init__(self, tenant, default_name: str) -> None:
        self.tenant = tenant
        self.name = (tenant.get("job_source") or {}).get("name") or default_name

    def _all(self) -> list[dict]:
        p = fixtures_dir() / "job_source" / f"{self.tenant.name}.json"
        return json.loads(p.read_text(encoding="utf-8")).get("items", []) if p.exists() else []

    def list_open(self) -> list[dict]:
        return [{k: v for k, v in i.items() if k != "text"} for i in self._all()]

    def get(self, ref: str) -> dict | None:
        return next((dict(i) for i in self._all() if i["ref"] == ref), None)


def build(ctx: dict) -> dict:
    return {"ports": {"JobSourcePort": FixtureJobSource(ctx["tenant"], "PeopleCore")}}
