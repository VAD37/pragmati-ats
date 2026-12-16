"""Hire steps after the reviewers answer. Shared core; the tenant differences are config (`hire_steps` in tenants/*.yaml).

- Order: a submittal moves forward one step at a time, and only once every required reviewer gave the tenant's approve answer for
  the person (`hire_steps.approve`: e.g. both reviewers' `Approve Candidate`, or a client lead's `Request Interview`), on the
  newest sent shortlist of the job that holds the person. Required roles apply even to imported submittals with no links.
  REJECTED and WITHDRAWN stay open from any non-final state.
- Interview (move to INTERVIEW_FINAL): a date and time with a zone, and an optional place or link text.
- Offer (move to OFFER_ACCEPTED): `hire_steps.offer.field` says what it takes. `amount`: a monthly amount in the tenant
  currency, checked by the position-budget port; a start date may come with it. `start_date`: a start date, never an amount.
- Salary-edit freeze (the matrix_approval mock's rule, folded into core): an amount changed after the `relock` reviewer approved
  reopens that reviewer's answer for the person (answer_resets, kind offer_changed). Every forward move needs all approvals, so the
  person is frozen at the offer until that reviewer approves again on the same link.
- Hold: the recruiter can ask a reviewer who answered the tenant's hold answer again, with a one-line note mailed to them.
- Masking: the amount is shown only to the roles in `hire_steps.offer.see`; never in an event, a mail, the CSV or a guest page.
"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from ats_core import flow, outbox
from ats_core import guest as guestmod
from ats_core.telemetry import emit

PLACE_MAX, NOTE_MAX, AMOUNT_MAX = 120, 200, 10**12
ASK_KIND = "review_reminder"  # a second message to a reviewer, like a reminder: no link in it


class StepError(Exception):
    def __init__(self, status: int, msg: str) -> None:
        super().__init__(msg)
        self.status, self.msg = status, msg


def conf(tenant) -> dict:
    c = tenant.get("hire_steps") or {}
    offer = {"field": "start_date", "see": ["recruiter", "fde", "admin"], **(c.get("offer") or {})}
    return {"approve": c.get("approve") or tenant["ui"]["guestActions"][0], "hold": c.get("hold"), "offer": offer}


def public(tenant) -> dict:
    """Public review and offer rules. Salary access stays server-side."""
    c = conf(tenant)
    o = c["offer"]
    return {"approve": c["approve"], "hold": c["hold"],
            **({"reserve_on_interview": True} if tenant.lock_exclusive_from == "INTERVIEW_FINAL" else {}),
            **({"required_reviewers": required} if (required := flow.required_reviewers(tenant)) else {}),
            "offer": {"field": o["field"], **({"currency": o.get("currency"), "period": o.get("period", "month")} if o["field"] == "amount" else {})}}


# ---- who still has to approve --------------------------------------------------------------------
def latest_reviews(cur, job_id: str, candidate_ids: list[int]) -> dict[int, dict]:
    """One current shortlist and CV per person. First send, not draft creation or reissue, dates a review."""
    if not candidate_ids:
        return {}
    cur.execute("SELECT DISTINCT ON (d.candidate_id) d.candidate_id, i.shortlist_id, i.cv_id"
                " FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id JOIN shortlists s ON s.id=i.shortlist_id"
                " JOIN guest_links l ON l.shortlist_id=s.id WHERE d.candidate_id=ANY(%s) AND s.job_id=%s"
                " GROUP BY d.candidate_id, i.shortlist_id, i.cv_id ORDER BY d.candidate_id, min(l.id) DESC, i.cv_id",
                (candidate_ids, job_id))
    return {r["candidate_id"]: r for r in cur.fetchall()}


def latest_review(cur, tenant, sub: dict) -> tuple[int, str] | None:
    """(shortlist id, ref) for this person's current review."""
    cid = sub["candidate_id"]
    r = latest_reviews(cur, sub["job_id"], [cid]).get(cid)
    if not r:
        return None
    ref = guestmod.cv_refs(cur, tenant, r["shortlist_id"]).get(r["cv_id"])
    return (r["shortlist_id"], ref) if ref else None


def not_approved(tenant, entries: list[dict]) -> dict | None:
    """None when every required reviewer approved; else {detail, reason, waiting, answers, frozen}."""
    ok = conf(tenant)["approve"]
    required = flow.required_reviewers(tenant)
    if not entries and not required:
        return {"detail": "no live reviewer for this person: reissue the review link", "reason": "not_approved", "waiting": [], "answers": [], "frozen": False}
    owed = [e["audience"] or "reviewer" for e in entries if e["action"] is None]
    present = {e["audience"] for e in entries}
    owed.extend(a for a in required if a not in present)
    other = [{"audience": e["audience"], "action": e["action"]} for e in entries if e["action"] and e["action"] != ok]
    if not owed and not other:
        return None
    frozen = any(e["action"] is None and (e.get("reset") or {}).get("kind") == "offer_changed" for e in entries)
    detail = f"waiting for {', '.join(owed)}" if owed else f"{other[0]['audience'] or 'a reviewer'} answered {other[0]['action']}"
    if frozen:
        detail += ": the offer changed after approval"
    return {"detail": detail, "reason": "not_approved", "waiting": owed, "answers": other, "frozen": frozen}


def gate(cur, tenant, sub: dict) -> dict | None:
    lr = latest_review(cur, tenant, sub)
    if lr is None:
        return not_approved(tenant, []) if flow.required_reviewers(tenant) else None
    sid, ref = lr
    return not_approved(tenant, flow.decisions(cur, tenant, sid).get(ref) or [])


# ---- the data a step takes -----------------------------------------------------------------------
def _when(v) -> datetime:
    if not isinstance(v, str) or len(v) > 40:
        raise StepError(400, "interview.at must be a date and time, e.g. 2026-12-20T09:30:00+07:00")
    try:
        d = datetime.fromisoformat(v)
    except ValueError:
        raise StepError(400, "interview.at must be a date and time, e.g. 2026-12-20T09:30:00+07:00") from None
    if d.tzinfo is None:
        raise StepError(400, "interview.at needs a time zone")
    return d


def _day(v, name: str) -> date:
    if isinstance(v, str) and len(v) == 10:
        try:
            return date.fromisoformat(v)
        except ValueError:
            pass
    raise StepError(400, f"{name} must be a date, e.g. 2027-01-05")


def _amount(v) -> int:
    ok = isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and v.is_integer()
    if not ok or not 0 < v <= AMOUNT_MAX:
        raise StepError(400, "offer.amount must be a whole positive number (monthly, in the tenant currency)")
    return int(v)


def fields(tenant, status: str, body: dict) -> dict:
    """Columns the move to `status` sets, from the request body. Raises StepError(400) with a plain reason."""
    if status == "INTERVIEW_FINAL":
        iv = body.get("interview")
        if not isinstance(iv, dict) or not iv.get("at"):
            raise StepError(400, "the interview needs interview.at: a date and time")
        place = iv.get("place")
        if place is not None and not isinstance(place, str):
            raise StepError(400, "interview.place must be text")
        return {"interview_at": _when(iv["at"]), "interview_place": (place or "").strip()[:PLACE_MAX] or None}
    if status == "OFFER_ACCEPTED":
        off = body.get("offer")
        if not isinstance(off, dict):
            raise StepError(400, "the offer step needs offer: {amount} or {start_date}")
        c = conf(tenant)["offer"]
        out: dict = {}
        if c["field"] == "amount":
            out.update(offer_amount=_amount(off.get("amount")), offer_currency=c.get("currency"))
        elif off.get("amount") is not None:
            raise StepError(400, "this deployment takes a start date, not an amount")
        if off.get("start_date") is not None or c["field"] == "start_date":
            out["start_date"] = _day(off.get("start_date"), "offer.start_date")
        return out
    return {}


def budget_refusal(cur, ports, job_id: str, amount: int | None) -> dict | None:
    """The position-budget port's answer on an offer amount: a 409 body when it blocks, else None."""
    budget = getattr(ports, "budget", None)
    if budget is None or amount is None:
        return None
    cur.execute("SELECT source_ref FROM jobs WHERE id=%s", (job_id,))
    ref = (cur.fetchone() or {}).get("source_ref") or job_id  # the requisition the budget lives on, when the job came from one
    if budget.check(ref, amount).get("blocked"):
        return {"detail": "the offer is above the position budget", "reason": "over_budget"}
    return None


def write(cur, sid: int, cols: dict) -> None:
    if not cols:
        return
    if "offer_amount" in cols or "start_date" in cols:
        cols = {**cols, "offer_set_at": datetime.now().astimezone()}
    keys = list(cols)
    cur.execute(f"UPDATE submittals SET {', '.join(f'{k}=%s' for k in keys)} WHERE id=%s", [*(cols[k] for k in keys), sid])


def event_props(cols: dict) -> dict:
    """What a step adds to submittal.moved: the interview time and the start date. Never the amount or the place text."""
    out = {}
    if cols.get("interview_at"):
        out["interview_at"] = cols["interview_at"].isoformat()
    if cols.get("start_date"):
        out["start_date"] = cols["start_date"].isoformat()
    if "offer_amount" in cols:
        out["offer_set"] = True
    return out


def role_of(cur) -> str:
    cur.execute("SELECT coalesce(current_setting('app.role', true), '') AS r")
    return cur.fetchone()["r"]


def facts(tenant, role: str, sub: dict | None) -> dict:
    """{interview, offer} of a submittal as `role` may read them. The amount only for roles in `hire_steps.offer.see`."""
    if not sub:
        return {"interview": None, "offer": None}
    c = conf(tenant)["offer"]
    iv = {"at": sub["interview_at"].isoformat(), "place": sub.get("interview_place")} if sub.get("interview_at") else None
    off = None
    if sub.get("offer_set_at") or sub.get("start_date") or sub.get("offer_amount") is not None:
        off = {"start_date": sub["start_date"].isoformat() if sub.get("start_date") else None}
        if c["field"] == "amount" and sub.get("offer_amount") is not None:
            if role in c["see"]:
                off.update(amount=sub["offer_amount"], currency=sub.get("offer_currency") or c.get("currency"), period=c.get("period", "month"))
            else:
                off["amount_hidden"] = True
    return {"interview": iv, "offer": off}


# ---- reopen a reviewer's answer ------------------------------------------------------------------
def reopen(cur, tenant, shortlist_id: int, audience: str, ref: str, kind: str, note: str | None, actor: str, job: dict) -> str | None:
    """Record the reset and queue one message to that reviewer's live link. Returns the outbox key, or None (no live link or address)."""
    cur.execute("INSERT INTO answer_resets(shortlist_id, audience, ref, kind, note, actor) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (shortlist_id, audience, ref, kind, note, actor))
    rid = cur.fetchone()["id"]
    emit(cur, "answer.reopened", {"shortlist_id": shortlist_id, "job_id": job["id"], "ref": ref, "audience": audience, "kind": kind}, actor=actor)
    cur.execute("SELECT * FROM guest_links WHERE shortlist_id=%s AND lower(audience)=lower(%s) ORDER BY id DESC LIMIT 1", (shortlist_id, audience))
    l = cur.fetchone()
    if not l or not l.get("email") or guestmod.link_status(l) != "active":
        return None
    if kind == "ask_again":
        subject = f"Please answer again: {job['title']}"[:120]
        body = f"{note}\n\n{ref}: please answer again. Use the Open shortlist button in the first email."
    else:
        subject = f"Offer changed, approve again: {job['title']}"[:120]
        body = f"{ref}: the offer changed after your approval. Please approve again. Use the Open shortlist button in the first email."
    key = f"answer-reset-{rid}"
    outbox.enqueue(cur, ASK_KIND, flow.MAIL_PORT, {"link_id": l["id"], "shortlist_id": shortlist_id, "job_id": job["id"], "audience": audience,
                                                   "to": l["email"], "subject": subject, "body": body}, key)
    return key


def register(app: FastAPI, tenant, *, st, need, limit) -> None:
    movers = tenant.permission("submittal_status")

    @app.post("/api/shortlists/{sid}/ask-again")
    async def ask_again(sid: int, request: Request, role: str = Depends(need(*movers))):
        """A reviewer answered the tenant's hold for one person: reopen that answer and mail them the recruiter's note."""
        limit(request)
        body = await request.json()
        body = body if isinstance(body, dict) else {}
        ref, aud = body.get("ref"), body.get("audience")
        note = str(body.get("note") or "").strip()[:NOTE_MAX]
        if not isinstance(ref, str) or not isinstance(aud, str) or not note:
            raise HTTPException(400, "ref, audience and a one-line note are needed")
        hold = conf(tenant)["hold"]
        s = st(request)
        with s.db.tx(role) as cur:
            cur.execute("SELECT s.id, j.id AS job_id, j.title FROM shortlists s JOIN jobs j ON j.id=s.job_id WHERE s.id=%s", (sid,))
            sl = cur.fetchone()
            if not sl:  # RLS hides another pod's shortlist: not yours reads the same as not found
                raise HTTPException(404, "shortlist not found")
            entries = flow.decisions(cur, tenant, sid).get(ref)
            if entries is None:
                raise HTTPException(404, "this person is not on the shortlist")
            e = next((x for x in entries if (x["audience"] or "").lower() == aud.lower()), None)
            if e is None:
                raise HTTPException(404, "no such reviewer for this person")
            if not hold or e["action"] != hold:
                raise HTTPException(409, f"only a {hold or 'hold'} answer can be asked again")
            if e["link_status"] != "active":
                raise HTTPException(409, "the review link is no longer active: reissue it first")
            key = reopen(cur, tenant, sid, e["audience"], ref, "ask_again", note, role, {"id": sl["job_id"], "title": sl["title"]})
        if key:
            await flow.deliver_now(s.outbox, [key])
        with s.db.tx(role) as cur:
            return {"ref": ref, "decisions": flow.decisions(cur, tenant, sid).get(ref) or []}

    @app.post("/api/submittals/{sid}/offer")
    async def edit_offer(sid: int, request: Request, role: str = Depends(need(*movers))):
        """Change the offer amount after the person accepted it. A change after the relock reviewer approved reopens that approval."""
        c = conf(tenant)["offer"]
        if c["field"] != "amount":
            raise HTTPException(404, "no offer amount on this deployment")
        if role not in c["see"]:
            raise HTTPException(403, "this role may not see the offer amount")
        body = await request.json()
        try:
            amount = _amount((body or {}).get("amount") if isinstance(body, dict) else None)
        except StepError as e:
            raise HTTPException(e.status, e.msg) from None
        s = st(request)
        keys: list[str] = []
        with s.db.tx(role) as cur:
            cur.execute("SELECT * FROM submittals WHERE id=%s FOR UPDATE", (sid,))
            sub = cur.fetchone()
            if not sub:
                raise HTTPException(404, "submittal not found")
            if sub["status"] != "OFFER_ACCEPTED":
                raise HTTPException(409, "the amount can change only while the offer is accepted and the person not yet placed")
            if blk := budget_refusal(cur, s.ports, sub["job_id"], amount):
                return JSONResponse(blk, status_code=409)
            changed = amount != sub.get("offer_amount")
            relocked = None
            if changed:
                cur.execute("UPDATE submittals SET offer_amount=%s, offer_currency=%s, offer_set_at=now() WHERE id=%s", (amount, c.get("currency"), sid))
                aud = c.get("relock")
                lr = latest_review(cur, tenant, sub) if aud else None
                if lr:
                    entries = flow.decisions(cur, tenant, lr[0]).get(lr[1]) or []
                    e = next((x for x in entries if (x["audience"] or "").lower() == aud.lower()), None)
                    if e and e["action"] == conf(tenant)["approve"]:  # approved before: that approval no longer covers this amount
                        cur.execute("SELECT id, title FROM jobs WHERE id=%s", (sub["job_id"],))
                        k = reopen(cur, tenant, lr[0], e["audience"], lr[1], "offer_changed", None, role, cur.fetchone())
                        keys += [k] if k else []
                        relocked = e["audience"]
                emit(cur, "offer.changed", {"submittal_id": sid, "candidate_id": sub["candidate_id"], "job_id": sub["job_id"],
                                            "relocked": relocked}, actor=role)
            cur.execute("SELECT * FROM submittals WHERE id=%s", (sid,))
            now = cur.fetchone()
            blk = gate(cur, tenant, now)
        if keys:
            await flow.deliver_now(s.outbox, keys)
        return {"id": sid, "status": now["status"], "changed": changed, "relocked": relocked, **facts(tenant, role, now),
                "frozen": bool(blk and blk["frozen"]), "waiting": blk["waiting"] if blk else []}
