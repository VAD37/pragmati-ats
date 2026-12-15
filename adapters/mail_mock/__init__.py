"""Mock mail (shared infra, both tenants) behind MailPort. It records each message in memory and never opens a network
connection: no real mail leaves the demo. The read route hides the link token; only the outbox and tests see the full message."""
from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter


class MockMail:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.seen: set[str] = set()
        self.fail = False

    def clear(self) -> None:
        self.sent.clear()
        self.seen.clear()
        self.fail = False

    async def deliver(self, payload: bytes, headers: dict[str, str]) -> tuple[int, dict]:
        if self.fail:
            return 503, {"error": "mail server unavailable (demo fault)"}
        p = json.loads(payload)
        key = headers.get("Idempotency-Key") or p.get("event_id")
        if key in self.seen:  # the same message twice: the first one counts
            return 409, {"error": "duplicate message", "event_id": key}
        self.seen.add(key)
        self.sent.append({"id": f"MAIL-{len(self.sent) + 1:04d}", "at": datetime.now(UTC).isoformat(), "to": p.get("to"),
                          "audience": p.get("audience"), "subject": p.get("subject"), "body": p.get("body"), "url": p.get("url"),
                          "link_id": p.get("link_id")})
        return 200, {"ok": True, "message_id": self.sent[-1]["id"]}

    def public(self) -> list[dict]:
        """What the mock route shows: who, what, when. Never the link (it is the reviewer's key)."""
        return [{k: m[k] for k in ("id", "at", "to", "audience", "subject", "link_id")} for m in self.sent]


def build(ctx: dict) -> dict:
    mail = MockMail()
    router = APIRouter(prefix="/mock/mail")

    @router.get("/messages")
    def messages():
        return mail.public()

    @router.post("/_control")
    def control(body: dict):
        if body.get("clear"):
            mail.clear()
        if "fail" in body:
            mail.fail = bool(body["fail"])
        return {"fail": mail.fail, "n": len(mail.sent)}

    return {"ports": {"MailPort": mail}, "router": router}
