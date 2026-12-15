"""Bench-Allocation ERP client demands behind JobSourcePort (standalone tenant): pod, client-neutral title, seats, start date, JD.

Same fixture shape as peoplecore_requisitions (fixtures/job_source/<tenant>.json); a real adapter would page the ERP's demand list."""
from __future__ import annotations

from adapters.peoplecore_requisitions import FixtureJobSource


def build(ctx: dict) -> dict:
    return {"ports": {"JobSourcePort": FixtureJobSource(ctx["tenant"], "Bench ERP")}}
