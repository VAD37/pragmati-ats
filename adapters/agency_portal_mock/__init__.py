"""Mock agency portal behind CvSourcePort (both tenants). Serves fixtures/intake/<tenant>-agency.json; files are paths under
fixtures/cvs/<tenant>/. Every CV arrives as an agency submission (source_type external_agency, the portal's agency name), so a person
another agency or a direct application already holds is flagged by the candidate master. No network; `seen` plays the cursor."""
from __future__ import annotations

import json

from ats_core.config import fixtures_dir
from ats_core.fixture_profiles import select_items


class FixtureCvSource:
    """A fixture inbox with optional job-specific decks for isolated demos."""

    def __init__(self, tenant, key: str, label: str, fixture: str, source_type: str = "external_direct") -> None:
        self.tenant, self.key, self.fixture, self.source_type = tenant, key, fixture, source_type
        doc = self._doc()
        self.agency = doc.get("agency")
        self.label = label

    def _doc(self) -> dict:
        p = fixtures_dir() / "intake" / f"{self.tenant.name}-{self.fixture}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def items(self, job_id: str) -> list[dict]:
        items = select_items(self.tenant, job_id, self.key, self._doc().get("items", []))
        return [{**i, "source_label": self.label} for i in items]

    def meta(self) -> dict:
        return {"source_type": self.source_type, **({"agency": self.agency} if self.source_type == "external_agency" else {})}

    def fetch_new(self, job_id: str, seen: frozenset[str] = frozenset()) -> list[dict]:
        base = fixtures_dir() / "cvs" / self.tenant.name
        out = []
        for i in self.items(job_id):
            p = base / i["file"]
            if i["key"] in seen or not p.is_file():
                continue
            out.append({**i, "file": p.name, "data": p.read_bytes()})
        return out


def label_of(tenant, key: str, default: str) -> str:
    srcs = (tenant.get("intake") or {}).get("sources") or {}
    return (srcs.get(key) or {}).get("label") or default


def build(ctx: dict) -> dict:
    t = ctx["tenant"]
    src = FixtureCvSource(t, "agency", "", "agency", "external_agency")
    src.label = label_of(t, "agency", f"Agency portal · {src.agency} (demo)" if src.agency else "Agency portal (demo)")
    return {"ports": {"CvSourcePorts": [src]}}
