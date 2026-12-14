"""Support tickets: the local record plus calls to SupportPort, always through the outbox (kind support.*)."""
from __future__ import annotations

from ats_core import outbox
from ats_core.db import J
from ats_core.telemetry import emit

TARGET = {"provider_limit": 15, "allowance": 240}  # minutes: P1 clock time, P3 business hours (placeholders, not SLAs)
SEVERITY = {"provider_limit": "P1", "allowance": "P3"}


def open_ticket(cur, ref: str, kind: str, summary: str, window_id: int | None = None) -> None:
    """Idempotent on `ref`: a second 429 or a second click never opens a second ticket."""
    cur.execute("INSERT INTO support_tickets(ref, kind, severity, summary, window_id) VALUES (%s,%s,%s,%s,%s) ON CONFLICT (ref) DO NOTHING RETURNING ref",
                (ref, kind, SEVERITY.get(kind, "P3"), summary, window_id))
    if cur.fetchone():
        outbox.enqueue(cur, "support.ticket", "SupportPort", {"op": "open", "ref": ref, "ticket_kind": kind,
                                                               "severity": SEVERITY.get(kind, "P3"), "summary": summary}, f"ticket-{ref}")


def post_update(cur, ref: str, note: str, actor: str | None = None) -> bool:
    cur.execute("SELECT ref, ticket_id FROM support_tickets WHERE ref=%s", (ref,))
    t = cur.fetchone()
    if not t:
        return False
    note = note.strip()[:120]
    cur.execute("SELECT count(*) AS n FROM jsonb_array_elements((SELECT notes FROM support_tickets WHERE ref=%s))", (ref,))
    n = cur.fetchone()["n"]
    outbox.enqueue(cur, "support.update", "SupportPort", {"op": "update", "ref": ref, "ticket_id": t["ticket_id"], "note": note}, f"ticket-{ref}-u{n + 1}")
    cur.execute("UPDATE support_tickets SET notes = notes || %s::jsonb, status=CASE WHEN status='closed' THEN status ELSE 'updated' END WHERE ref=%s",
                (J([{"at": _now(cur), "note": note, "by": actor or "system"}]), ref))
    emit(cur, "support.ticket_updated", {"ticket_id": t["ticket_id"], "note": note}, actor=actor)
    return True


def close_ticket(cur, ref: str | None, note: str) -> None:
    if not ref:
        return
    cur.execute("UPDATE support_tickets SET status='closed' WHERE ref=%s AND status<>'closed' RETURNING ticket_id", (ref,))
    t = cur.fetchone()
    if t:
        outbox.enqueue(cur, "support.close", "SupportPort", {"op": "close", "ref": ref, "ticket_id": t["ticket_id"], "note": note}, f"ticket-{ref}-close")


def apply_result(cur, payload: dict, body: dict) -> None:
    """The adapter answered an outbox message: record the ticket id the first time."""
    if payload.get("op") != "open" or not body.get("id"):
        return
    cur.execute("UPDATE support_tickets SET ticket_id=%s, received_at=now(), target_minutes=%s, status=CASE WHEN status='opening' THEN 'open' ELSE status END"
                " WHERE ref=%s AND ticket_id IS NULL RETURNING kind", (body["id"], body.get("target_response_min"), payload["ref"]))
    if cur.fetchone():
        emit(cur, "support.ticket_opened", {"ticket_id": body["id"], "target_min": body.get("target_response_min"), "severity": payload.get("severity")})


def _now(cur) -> str:
    cur.execute("SELECT now()::text AS t")
    return cur.fetchone()["t"]


def view(cur, ref: str | None) -> dict | None:
    """Shape for the API: null until the adapter has returned an id."""
    if not ref:
        return None
    cur.execute("SELECT * FROM support_tickets WHERE ref=%s", (ref,))
    t = cur.fetchone()
    if not t or not t["ticket_id"]:
        return None
    notes = t["notes"] or []
    return {"id": t["ticket_id"], "status": t["status"], "opened_at": t["received_at"].isoformat() if t["received_at"] else None,
            "target_minutes": t["target_minutes"], "last_update": notes[-1] if notes else None}
