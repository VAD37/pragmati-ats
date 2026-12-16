"""Chasing a reviewer, and taking a shortlist's decision trail out of the app. Mounted by app.py with one line.

- Remind: `POST /api/shortlists/{sid}/links/{link_id}/remind` sends a second message through the mail port to a reviewer who still
  owes an answer. A link's key is stored as a hash only, so the reminder cannot repeat the link: it points at the first message.
  At most one reminder per link per hour.
- `sla` on each link of the shortlist payload: "Auto-Reminder Sent" after a reminder, "SLA Escalated" once the link is older than
  the tenant's threshold (`guest.escalate_after_hours`, default 48) and the reviewer still owes an answer. Null otherwise.
- Export: `GET /api/shortlists/{sid}/export?format=csv`, one line per person and reviewer. No token, no address.
"""
from __future__ import annotations

import csv
import io
from datetime import UTC, datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from ats_core import flow, mailtpl, outbox, security
from ats_core import guest as guestmod
from ats_core.telemetry import emit

REMIND_KIND = "review_reminder"
GAP = timedelta(hours=1)
REMINDED, ESCALATED = "Auto-Reminder Sent", "SLA Escalated"
DEFAULT_ESCALATE_H = 48
# the stage words the shortlist screen shows (web/src/core/strings/evidence.ts), not the raw enum
STAGE_LABEL = {"SUBMITTED": "Submitted", "INTERVIEW_FINAL": "Interview", "OFFER_ACCEPTED": "Offer accepted", "PLACED": "Placed",
               "REJECTED": "Rejected", "WITHDRAWN": "Withdrawn", "CANCELLED": "Cancelled"}
CSV_COLUMNS = ("job", "unit", "person", "name", "reviewer", "decision", "reason", "answered_at", "stage", "stage_reason", "interview_at", "start_date")


def pending_reviews(cur, tenant, sid: int) -> dict[str, list[dict]]:
    """Only current, available people count towards the reminder and its denominator."""
    from ats_core import steps

    dec = flow.decisions(cur, tenant, sid)
    gone = flow._withdrawn_refs(cur, tenant, sid)
    refs = guestmod.cv_refs(cur, tenant, sid)
    cur.execute("SELECT s.job_id, d.id AS cv_id, d.candidate_id FROM shortlists s JOIN shortlist_items i ON i.shortlist_id=s.id"
                " JOIN cv_documents d ON d.id=i.cv_id WHERE s.id=%s", (sid,))
    rows = cur.fetchall()
    if not rows:
        return {}
    current = steps.latest_reviews(cur, rows[0]["job_id"], [r["candidate_id"] for r in rows if r["candidate_id"]])
    for r in rows:
        if current.get(r["candidate_id"], {}).get("shortlist_id", sid) != sid:
            gone.add(refs.get(r["cv_id"]))
    return {ref: entries for ref, entries in dec.items() if ref not in gone}


def owing(dec: dict[str, list[dict]]) -> dict[int, int]:
    """{link_id: people this reviewer has not answered for yet}."""
    out: dict[int, int] = {}
    for entries in dec.values():
        for e in entries:
            if e["action"] is None:
                out[e["link_id"]] = out.get(e["link_id"], 0) + 1
    return out


def sla_of(tenant, row: dict, owes: bool, now: datetime | None = None) -> dict:
    """The reviewer-SLA facts of one link. `state` is set only while the reviewer still owes an answer on a live link."""
    now = now or datetime.now(UTC)
    n, at, state = row.get("reminders") or 0, row.get("reminded_at"), None
    if owes and guestmod.link_status(row) == "active":
        hours = float(tenant.guest.get("escalate_after_hours", DEFAULT_ESCALATE_H))
        if now - row["created_at"] >= timedelta(hours=hours):
            state = ESCALATED
        elif n:
            state = REMINDED
    return {"state": state, "reminded_at": at.isoformat() if at else None, "reminders": n}


def with_sla(cur, tenant, shortlist_id: int, rows: list[dict], links: list[dict], now: datetime | None = None) -> list[dict]:
    """Add `sla` to the public links of one shortlist (same order as `rows`)."""
    owes = owing(pending_reviews(cur, tenant, shortlist_id)) if rows else {}
    by = {r["id"]: r for r in rows}
    return [{**l, "sla": sla_of(tenant, by[l["id"]], l["id"] in owes, now)} for l in links]


def _cell(v) -> str:
    """A CSV cell that a spreadsheet will not run as a formula."""
    s = "" if v is None else str(v).replace("\r", " ").replace("\n", " ")
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t") else s


def trail_rows(tenant, role: str, view: dict) -> list[dict]:
    """One line per person and reviewer from the shortlist payload. The name column is filled only where the caller may read names
    and the tenant does not send blind shortlists; reviewers are named by audience, never by address."""
    named = role != security.VIEWER and not tenant.guest.get("always_blind")
    out = []
    for it in view["items"]:
        base = {"job": view["job_title"], "unit": view["unit"], "person": it.get("alias") or it.get("ref"),
                "name": it.get("display_name") if named else "", "stage": STAGE_LABEL.get(it.get("status") or "", it.get("status") or ""), "stage_reason": it.get("exit_reason") or "",
                "interview_at": (it.get("interview") or {}).get("at") or "", "start_date": (it.get("offer") or {}).get("start_date") or ""}  # never the amount
        for d in it.get("decisions") or [{}]:
            out.append({**base, "reviewer": d.get("audience") or "", "decision": d.get("action") or ("Pending" if d else ""),
                        "reason": d.get("reason") or "", "answered_at": d.get("at") or ""})
    return out


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([_cell(r.get(c)) for c in CSV_COLUMNS])
    return buf.getvalue()


def register(app: FastAPI, tenant, *, st, writer, reader, limit, shortlist_view) -> None:
    @app.post("/api/shortlists/{sid}/links/{link_id}/remind")
    async def remind(sid: int, link_id: int, request: Request, role: str = Depends(writer)):
        limit(request)
        s = st(request)
        if s.ports.mail is None:
            raise HTTPException(503, "mail delivery is not set up")
        with s.db.tx(role) as cur:
            cur.execute("SELECT * FROM guest_links WHERE id=%s AND shortlist_id=%s FOR UPDATE", (link_id, sid))
            l = cur.fetchone()
            if not l:  # RLS hides another pod's links: not yours reads the same as not found
                raise HTTPException(404, "link not found")
            if not l.get("audience") or not l.get("email"):
                raise HTTPException(409, "this link was made without a reviewer address")
            if guestmod.link_status(l) != "active":
                raise HTTPException(409, "the link is no longer active")
            reviews = pending_reviews(cur, tenant, sid)
            waiting = owing(reviews).get(link_id, 0)
            if not waiting:
                raise HTTPException(409, "no outstanding answers on this link")
            now = datetime.now(UTC)
            if l.get("reminded_at") and now - l["reminded_at"] < GAP:
                return JSONResponse({"detail": "one reminder per link per hour", "next_allowed_at": (l["reminded_at"] + GAP).isoformat()}, status_code=409)
            cur.execute("UPDATE guest_links SET reminded_at=now(), reminders=reminders+1 WHERE id=%s RETURNING reminders", (link_id,))
            n = cur.fetchone()["reminders"]
            cur.execute("SELECT s.job_id, j.title, j.unit"
                        " FROM shortlists s JOIN jobs j ON j.id=s.job_id WHERE s.id=%s", (sid,))
            job = cur.fetchone()
            key = f"review-reminder-{link_id}-{n}"
            if tenant.get("review_mail"):  # the tenant's reminder template (mailtpl.py); no link in it
                m = mailtpl.render_reminder(tenant, audience=l["audience"], job=job, waiting=waiting, n=len(reviews), created_at=l["created_at"], expires_at=l["expires_at"])
                subject, body, extra = m["subject"], m["text"], {"html": m["html"]}
            else:
                subject, extra = f"Reminder: shortlist for review: {job['title']}"[:120], {}
                body = (f"{waiting} profile{'s' if waiting != 1 else ''} still wait{'s' if waiting == 1 else ''} for your answer ({l['audience']}).\n"
                        f"Open the review link from the first message. It expires on {l['expires_at'].isoformat()[:16].replace('T', ' ')} UTC.")
            outbox.enqueue(cur, REMIND_KIND, flow.MAIL_PORT, {"link_id": link_id, "shortlist_id": sid, "job_id": job["job_id"], "audience": l["audience"],
                                                               "to": l["email"], "subject": subject, "body": body, **extra}, key)
            emit(cur, "link.reminded", {"link_id": link_id, "shortlist_id": sid, "job_id": job["job_id"], "audience": l["audience"], "reminders": n}, actor=role)
        await flow.deliver_now(s.outbox, [key])  # a failure stays on the outbox and retries as usual
        with s.db.tx(role) as cur:
            rows = [r for r in flow.link_rows(cur, sid) if r["id"] == link_id]
            return with_sla(cur, tenant, sid, rows, flow.public_links(cur, rows))[0]

    @app.get("/api/shortlists/{sid}/export")
    def export_trail(sid: int, request: Request, format: str = "csv", role: str = Depends(reader)):
        if format != "csv":
            raise HTTPException(400, "format must be csv")
        with st(request).db.tx(role) as cur:
            view = shortlist_view(cur, sid)
            emit(cur, "shortlist.exported", {"shortlist_id": sid, "job_id": view["job_id"], "format": "csv", "n_items": len(view["items"])}, actor=role)
        return Response(to_csv(trail_rows(tenant, role, view)), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="shortlist-{sid}.csv"', "Cache-Control": "no-store"})
