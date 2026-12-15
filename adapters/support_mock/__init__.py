"""Mock support desk (shared infra, both tenants). Sequential ids SUP-0412..., received now, target by kind. No network."""
from __future__ import annotations

import itertools
import json
from datetime import UTC, datetime

TARGETS = {"provider_limit": 15, "allowance": 240}  # minutes; placeholders, not contracted SLAs
KEEP, NOTES = 500, 50  # tickets and notes per ticket kept in memory (newest)
_DESKS: list = []  # every desk built, so the demo reset can empty them (clear)


def clear() -> None:
    for d in _DESKS:
        d.tickets.clear()


class MockSupport:
    def __init__(self, get_app=None) -> None:
        self.get_app = get_app
        self._mem = itertools.count(412)
        self.tickets: dict[str, dict] = {}

    def _next(self) -> int:
        app = self.get_app() if self.get_app else None
        db = getattr(getattr(app, "state", None), "db", None)
        if db is None:
            return next(self._mem)
        with db.tx(None) as cur:  # the sequence lives in Postgres so ids survive restarts
            cur.execute("SELECT nextval('support_ticket_seq') AS n")
            return int(cur.fetchone()["n"])

    def open_ticket(self, kind: str, severity: str, summary: str) -> dict:
        t = {"id": f"SUP-{self._next():04d}", "received_at": datetime.now(UTC).isoformat(), "target_response_min": TARGETS.get(kind, 240),
             "status": "open", "severity": severity, "summary": summary, "notes": []}
        self.tickets[t["id"]] = t
        while len(self.tickets) > KEEP:
            self.tickets.pop(next(iter(self.tickets)))
        return {k: t[k] for k in ("id", "received_at", "target_response_min", "status")}

    def post_update(self, ticket_id: str, note: str) -> dict:
        t = self.tickets.setdefault(ticket_id, {"id": ticket_id, "notes": [], "status": "open"})
        t["notes"].append(note)
        del t["notes"][:-NOTES]
        return {"id": ticket_id, "status": "updated"}

    def close(self, ticket_id: str, note: str) -> dict:
        t = self.tickets.setdefault(ticket_id, {"id": ticket_id, "notes": [], "status": "open"})
        t["status"] = "closed"
        t["notes"].append(note)
        return {"id": ticket_id, "status": "closed"}

    async def deliver(self, payload: bytes, headers: dict[str, str]) -> tuple[int, dict]:
        p = json.loads(payload)
        op = p.get("op")
        if op == "open":
            return 200, self.open_ticket(p.get("ticket_kind", ""), p.get("severity", "P3"), p.get("summary", ""))
        if op == "update":
            return 200, self.post_update(p.get("ticket_id") or "", p.get("note", ""))
        return 200, self.close(p.get("ticket_id") or "", p.get("note", ""))


def build(ctx: dict) -> dict:
    desk = MockSupport(ctx.get("get_app"))
    _DESKS[:] = [*_DESKS[-3:], desk]  # one per app built (tests build many); the newest few are enough to clear
    return {"ports": {"SupportPort": desk}}
