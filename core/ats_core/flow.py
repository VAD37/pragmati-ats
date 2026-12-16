"""Reviewer flow: one review link per named reviewer, delivery through the outbox to the mail port, answers kept per reviewer,
a submittal per person at send, and the next step after an answer. Routes stay thin; this module holds the rules.

- A reviewer is a guest link with an `audience`. Two reviewers on one shortlist never overwrite each other.
- A person is `decided` once all required reviewers have answered (all live reviewers for open review).
  A link is an invitation, not proof of a person's identity. The demo simulates separate roles with separate addresses.
- The link's key (its token) is stored as a hash only. It rides the outbox payload until the mail port took it, then it is cut out.
"""
from __future__ import annotations

import re
from collections import Counter

from ats_core import guest as guestmod
from ats_core import handoff, outbox, submittals
from ats_core.telemetry import emit

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+$")
MAX_RECIPIENTS = 6
AUDIENCE_MAX = 60
MAIL_KIND, MAIL_PORT = "review_link", "MailPort"


class RecipientError(ValueError):
    pass


def required_reviewers(tenant) -> list[str]:
    return (tenant.get("hire_steps") or {}).get("required_reviewers") or []


def check_assignments(cur, tenant, shortlist_id: int, recipients: list[dict]) -> None:
    """Reserve distinct destinations for required roles across sends, including people invited one at a time."""
    required = required_reviewers(tenant)
    if not required:
        return
    labels = {a.casefold(): a for a in required}
    for row in recipients:
        role = labels.get(row["audience"].casefold())
        if not role:
            raise RecipientError(f"Choose a configured reviewer: {', '.join(required)}")
        row["audience"] = role
    assigned = _assignments(required, [*link_rows(cur, shortlist_id), *recipients])
    if any(row["audience"] not in assigned for row in recipients):
        raise RecipientError("Use a different email address for each required reviewer.")


def _assignments(required: list[str], rows: list[dict]) -> dict[str, dict]:
    """Newest invitation for each role. Legacy rows with a missing or shared destination cannot count."""
    latest = {(r.get("audience") or "").casefold(): r for r in rows}
    by_role = {a: latest[a.casefold()] for a in required if a.casefold() in latest}
    addresses = {a: (r.get("email") or "").strip().casefold() for a, r in by_role.items()}
    counts = Counter(addresses.values())
    return {a: r for a, r in by_role.items() if addresses[a] and counts[addresses[a]] == 1}


def clean_recipients(raw) -> list[dict]:
    """`recipients` from the request -> [{audience, email}]. Raises RecipientError with a plain reason."""
    if not isinstance(raw, list) or not raw:
        raise RecipientError("recipients must be a non-empty list of {audience, email}")
    if len(raw) > MAX_RECIPIENTS:
        raise RecipientError(f"at most {MAX_RECIPIENTS} recipients per send")
    out, seen = [], set()
    for r in raw:
        if not isinstance(r, dict):
            raise RecipientError("each recipient is {audience, email}")
        aud, email = str(r.get("audience") or "").strip(), str(r.get("email") or "").strip()
        if not aud or len(aud) > AUDIENCE_MAX:
            raise RecipientError(f"each recipient needs an audience of 1 to {AUDIENCE_MAX} characters")
        if len(email) > 254 or not EMAIL.match(email):
            raise RecipientError(f"the email for {aud} is not an address")
        if aud.lower() in seen:
            raise RecipientError(f"{aud} is listed twice")
        seen.add(aud.lower())
        out.append({"audience": aud, "email": email})
    return out


def ref_of(tenant, position: int) -> str:  # a label for a number; which number a CV has is guest.job_refs
    return f"{tenant.guest.get('ref_prefix', 'Candidate')} #{position:02d}"


def mail_key(link_id: int) -> str:
    return f"review-link-{link_id}"


def placement_key(candidate_id: int, submittal_id: int) -> str:
    return handoff.key(candidate_id, submittal_id)


# ---- delivery ------------------------------------------------------------------------------------
def queue_mail(cur, link: dict, job: dict, n_items: int, base_url: str, tenant=None, ports=None) -> str:
    """Put the review email for one reviewer on the outbox. Returns the outbox key.

    With the tenant: the email from its template for this audience (mailtpl.py), plus a copy with the key masked (`view`) that stays
    on the outbox row after delivery, so the sender can see what the reviewer got. Without: the two-line plain message."""
    key = mail_key(link["id"])
    url = base_url.rstrip("/") + link["url"]
    extra: dict = {}
    if tenant is not None and (tenant.get("review_mail") or {}):
        from datetime import UTC, datetime

        from ats_core import mailtpl

        exp = datetime.fromisoformat(link["expires_at"])
        cur.execute("SELECT keyword_cv_ids FROM guest_links WHERE id=%s", (link["id"],))
        kw = list((cur.fetchone() or {}).get("keyword_cv_ids") or [])
        m = mailtpl.render(cur, tenant, ports, link["shortlist_id"], audience=link.get("audience"), blind=link["blind"],
                           created_at=datetime.now(UTC), expires_at=exp, base_url=base_url, token=link["token"],
                           keyword_ids=kw)
        subject, body = m["subject"], m["text"]
        extra = {"html": m["html"], "view": mailtpl.masked(m, link["token"])}
    else:
        subject = f"Shortlist for review: {job['title']}"[:120]
        body = (f"{n_items} profiles are ready for your review ({link['audience']}).\n{url}\n"
                f"The link is read-only and expires on {link['expires_at'][:16].replace('T', ' ')} UTC. No account is needed.")
    outbox.enqueue(cur, MAIL_KIND, MAIL_PORT, {"link_id": link["id"], "shortlist_id": link["shortlist_id"], "job_id": job["id"],
                                               "audience": link["audience"], "to": link["email"], "subject": subject, "body": body, "url": url, **extra}, key)
    return key


def mark_delivered(cur, item: dict) -> None:
    """Called by the outbox once the mail port took a review link: stamp the link, cut the key out of the stored payload (the masked
    `view` stays), say so."""
    p = item["payload"] or {}
    cur.execute("UPDATE guest_links SET delivered_at=now() WHERE id=%s AND delivered_at IS NULL RETURNING shortlist_id, audience", (p.get("link_id"),))
    r = cur.fetchone()
    cur.execute("UPDATE outbox SET payload = payload - 'url' - 'body' - 'html' WHERE id=%s", (item["id"],))
    if r:
        emit(cur, "link.delivered", {"link_id": p.get("link_id"), "shortlist_id": r["shortlist_id"], "job_id": p.get("job_id"), "audience": r["audience"]})


async def deliver_now(ob: outbox.Outbox, keys: list[str]) -> None:
    """Send these outbox rows now instead of waiting for the loop's next tick. A failure stays on the outbox and retries as usual."""
    if not keys:
        return
    with ob.db.tx() as cur:
        cur.execute("SELECT * FROM outbox WHERE idempotency_key = ANY(%s) AND status='pending' ORDER BY id FOR UPDATE SKIP LOCKED", (keys,))
        items = cur.fetchall()
    for it in items:
        await ob._send(it)


def delivery(cur, links: list[dict]) -> dict[int, dict]:
    """{link_id: {status: sent|queued|failed|none, at}} from the link row and its outbox row."""
    keys = {mail_key(l["id"]): l["id"] for l in links}
    rows = {}
    if keys:
        cur.execute("SELECT idempotency_key, status FROM outbox WHERE idempotency_key = ANY(%s)", (list(keys),))
        rows = {keys[r["idempotency_key"]]: r["status"] for r in cur.fetchall()}
    out = {}
    for l in links:
        at = l.get("delivered_at")
        if at:
            out[l["id"]] = {"status": "sent", "at": at.isoformat()}
        elif l["id"] in rows:
            out[l["id"]] = {"status": "failed" if rows[l["id"]] == "dead" else "queued", "at": None}
        else:
            out[l["id"]] = {"status": "none", "at": None}
    return out


def link_rows(cur, shortlist_id: int) -> list[dict]:
    cur.execute("SELECT * FROM guest_links WHERE shortlist_id=%s ORDER BY id", (shortlist_id,))
    return cur.fetchall()


def public_links(cur, rows: list[dict]) -> list[dict]:
    """Links as the recruiter side reads them: no token, with the reviewer, the delivery state, and the link's scope and use (linksec)."""
    from ats_core import linksec  # local: linksec builds on this module

    dv = delivery(cur, rows)
    return linksec.decorate(cur, rows, [{**guestmod.public_link(l), "delivery": dv[l["id"]]} for l in rows])


# ---- answers per reviewer ------------------------------------------------------------------------
def decisions(cur, tenant, shortlist_id: int, rows: list[dict] | None = None, *, cv_refs: dict[int, str] | None = None) -> dict[str, list[dict]]:
    """{ref: [{audience, link_id, link_status, action, reason, at}]}: one entry per reviewer.

    Required roles always appear on a sent shortlist. Expiry stops new answers, not the obligation or an existing decision.
    With no required roles, use the newest answered or live link for each audience, or the link itself if anonymous.
    An answer older than the newest reset of that reviewer for that person (answer_resets: asked again after a hold, or the offer
    changed after approval) counts as pending; `reset` says why. A reopened reviewer stays owed even when the link died: reissue it."""
    rows = link_rows(cur, shortlist_id) if rows is None else rows
    refs = list((guestmod.cv_refs(cur, tenant, shortlist_id) if cv_refs is None else cv_refs).values())
    required = required_reviewers(tenant) if rows else []
    if required:
        assigned = _assignments(required, rows)
        rows = [{**row, "audience": role} for role, row in assigned.items()]
    ans, resets = {}, {}
    if rows:
        cur.execute("SELECT DISTINCT ON (link_id, ref) link_id, ref, action, reason, created_at FROM guest_answers"
                    " WHERE link_id = ANY(%s) ORDER BY link_id, ref, id DESC", ([l["id"] for l in rows],))
        ans = {(a["link_id"], a["ref"]): a for a in cur.fetchall()}
        cur.execute("SELECT DISTINCT ON (lower(audience), ref) lower(audience) AS aud, ref, kind, note, created_at FROM answer_resets"
                    " WHERE shortlist_id=%s ORDER BY lower(audience), ref, id DESC", (shortlist_id,))
        resets = {(r["aud"], r["ref"]): r for r in cur.fetchall()}
    out: dict[str, list[dict]] = {}
    for ref in refs:
        by: dict[object, dict] = {}
        for l in rows:  # oldest first: a newer link of the same audience replaces an older one, unless only the older one answered
            st = guestmod.link_status(l)
            a = ans.get((l["id"], ref))
            rs = resets.get(((l.get("audience") or "").lower(), ref)) if l.get("audience") else None
            reopened = a is not None and rs is not None and a["created_at"] <= rs["created_at"]
            if reopened:
                a = None
            if not required and a is None and st != "active" and not reopened:
                continue
            who = ("a", l["audience"].lower()) if l.get("audience") else ("l", l["id"])
            e = {"audience": l.get("audience"), "link_id": l["id"], "link_status": st, "action": a["action"] if a else None,
                 "reason": a["reason"] if a else None, "at": a["created_at"].isoformat() if a else None,
                 "reset": {"kind": rs["kind"], "note": rs["note"], "at": rs["created_at"].isoformat()} if rs and a is None else None}
            if a is not None or who not in by or by[who]["action"] is None:
                by[who] = e
        if required:
            out[ref] = [by.get(("a", role.lower())) or {
                "audience": role, "link_id": f"missing:{role}", "link_status": "missing",
                "action": None, "reason": None, "at": None, "reset": None,
            } for role in required]
        else:
            out[ref] = sorted(by.values(), key=lambda e: e["link_id"])
    return out


def decided(entries: list[dict]) -> bool:
    return bool(entries) and all(e["action"] for e in entries)


def after_answer(cur, tenant, link: dict, ref: str) -> bool:
    """A reviewer just answered. Emit decision.logged once per person when the review is complete."""
    sid = link["shortlist_id"]
    entries = decisions(cur, tenant, sid).get(ref) or []
    if not decided(entries):
        return False
    cur.execute("SELECT 1 FROM events WHERE name='decision.logged' AND props->>'shortlist_id'=%s AND props->>'ref'=%s LIMIT 1", (str(sid), ref))
    if cur.fetchone():
        return False
    cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (sid,))
    job_id = (cur.fetchone() or {}).get("job_id")
    emit(cur, "decision.logged", {"job_id": job_id, "shortlist_id": sid, "ref": ref, "reviewers": len(entries),
                                  "link_ids": [e["link_id"] for e in entries],
                                  **({"audiences": required} if (required := required_reviewers(tenant)) else {}),
                                  "actions": [e["action"] for e in entries]}, actor="guest")
    return True


# ---- submittals: created at send, moved after an answer --------------------------------------------
def submit_shortlist(cur, shortlist_id: int, job: dict, skip_cv_ids: set[int] | frozenset = frozenset()) -> list[dict]:
    """One submittal (SUBMITTED) per person on a sent shortlist, in the job's pod. Idempotent: a person already submitted for this job is kept as is."""
    cur.execute("SELECT i.cv_id, d.candidate_id, d.flags FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id"
                " WHERE i.shortlist_id=%s ORDER BY i.position", (shortlist_id,))
    out = []
    for r in cur.fetchall():
        if r["candidate_id"] is None or "erased" in (r["flags"] or []) or r["cv_id"] in skip_cv_ids:
            continue
        cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id, status",
                    (r["candidate_id"], job["id"], job.get("pod_id")))
        s = cur.fetchone()
        if s:
            emit(cur, "submittal.moved", {"submittal_id": s["id"], "candidate_id": r["candidate_id"], "job_id": job["id"], "from": None, "to": s["status"]})
        else:
            cur.execute("SELECT id, status FROM submittals WHERE candidate_id=%s AND job_id=%s AND pod_id IS NOT DISTINCT FROM %s",
                        (r["candidate_id"], job["id"], job.get("pod_id")))
            s = cur.fetchone()
        if s:
            out.append({"cv_id": r["cv_id"], "candidate_id": r["candidate_id"], "submittal_id": s["id"], "status": s["status"]})
    return out


def submittals_for(cur, job: dict, candidate_ids: list[int]) -> dict[int, dict]:
    """{candidate_id: {id, status}} for this job (and its pod)."""
    ids = [c for c in candidate_ids if c is not None]
    if not ids:
        return {}
    cur.execute("SELECT id, candidate_id, status, exit_reason, interview_at, interview_place, offer_amount, offer_currency, start_date, offer_set_at"
                " FROM submittals WHERE job_id=%s AND candidate_id = ANY(%s) AND pod_id IS NOT DISTINCT FROM %s",
                (job["id"], ids, job.get("pod_id")))
    return {r["candidate_id"]: r for r in cur.fetchall()}


def sync_states(cur, ports, keys: list[str]) -> dict[str, dict]:
    """{outbox key: {state: sent|held|queued|failed, attempts, ...}} for hire events. `held`: the downstream system refused it for now
    (a lock or a maintenance window) and the outbox retries, or it is still queued while that system says it is holding."""
    if not keys:
        return {}
    hire = getattr(ports, "hire", None)
    held = hire.held() if hire is not None and hasattr(hire, "held") else None
    cur.execute("SELECT id, idempotency_key, status, attempts, receipt FROM outbox WHERE idempotency_key = ANY(%s)", (keys,))
    out = {}
    for r in cur.fetchall():
        state = handoff.state_of(r, bool(held))
        st = {"state": state, "attempts": r["attempts"], "outbox_id": r["id"], **({"ref": r["receipt"]} if r["receipt"] else {})}
        if state == "held":
            st.update(held or {})
        out[r["idempotency_key"]] = st
    return out


def item_fields(cur, tenant, ports, job: dict, shortlist_id: int, items: list[dict], rows: list[dict]) -> int:
    """Add alias, decisions, decided, submittal_id, status, next_status, sync, and the hire steps (interview, offer, waiting, frozen;
    steps.py) to each shortlist item (each has `ref`, `candidate_id`). Returns how many are decided."""
    from ats_core import steps  # local: steps builds on this module

    dec = decisions(cur, tenant, shortlist_id, rows)
    subs = submittals_for(cur, job, [i.get("candidate_id") for i in items])
    keys = [placement_key(c, s["id"]) for c, s in subs.items() if s["status"] == "PLACED"]
    sync = sync_states(cur, ports, keys)
    role = steps.role_of(cur)
    latest = steps.latest_reviews(cur, job["id"], list(subs)) if rows else {}
    n = 0
    for it in items:
        d = dec.get(it["ref"], [])
        s = subs.get(it.get("candidate_id"))
        blk = steps.not_approved(tenant, d) if d else None
        current = latest.get(it.get("candidate_id"), {}).get("shortlist_id")
        if current and current != shortlist_id:
            it["current_review_id"] = current
        it.update(alias=it["ref"], decisions=d, decided=decided(d), submittal_id=s["id"] if s else None, status=s["status"] if s else None,
                  next_status=submittals.next_of(s["status"]) if s and current == shortlist_id else None, exit_reason=s.get("exit_reason") if s else None,
                  sync=sync.get(placement_key(it["candidate_id"], s["id"])) if s and s["status"] == "PLACED" else None,
                  waiting=[e["audience"] or "reviewer" for e in d if e["action"] is None], frozen=bool(blk and blk["frozen"]),
                  **steps.facts(tenant, role, s))
        n += bool(it["decided"] and not it.get("withdrawn"))  # a person withdrawn since (held by another pod) is not counted
    return n


# ---- lists and facts -----------------------------------------------------------------------------
def _withdrawn_refs(cur, tenant, shortlist_id: int) -> set:
    """Refs on this shortlist withdrawn because another pod or job holds the person (locks.withdrawn_on)."""
    from ats_core import locks

    gone = locks.withdrawn_on(cur, shortlist_id, tenant)
    if not gone:
        return set()
    refs = guestmod.cv_refs(cur, tenant, shortlist_id)
    return {refs.get(cv) for cv in gone} - {None}


def list_shortlists(cur, tenant, include_unsent: bool = False) -> list[dict]:
    """Shortlists the caller can see (RLS), newest first: job, counts, reviewers and links. Only sent ones unless asked."""
    cur.execute("SELECT s.id, s.job_id, s.created_at, j.title AS job_title, j.unit, j.pod_id,"
                " (SELECT count(*) FROM shortlist_items i WHERE i.shortlist_id=s.id) AS n_items,"
                " (SELECT min(l.created_at) FROM guest_links l WHERE l.shortlist_id=s.id) AS sent_at"
                " FROM shortlists s JOIN jobs j ON j.id=s.job_id ORDER BY sent_at DESC NULLS LAST, s.id DESC")
    out = []
    for s in cur.fetchall():
        if s["sent_at"] is None and not include_unsent:
            continue
        rows = link_rows(cur, s["id"])
        dec = decisions(cur, tenant, s["id"], rows)
        # Keep all people visible in a draft so the recruiter can remove anyone unavailable before sending.
        gone = _withdrawn_refs(cur, tenant, s["id"]) if rows else set()
        dec = {ref: e for ref, e in dec.items() if ref not in gone}
        links = public_links(cur, rows)
        answered_by: dict[int | str, int] = {}
        for entries in dec.values():
            for e in entries:
                answered_by[e["link_id"]] = answered_by.get(e["link_id"], 0) + (e["action"] is not None)
        cur.execute("SELECT count(DISTINCT sub.candidate_id) AS n FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id"
                    " JOIN submittals sub ON sub.candidate_id=d.candidate_id AND sub.job_id=%s AND sub.pod_id IS NOT DISTINCT FROM %s"
                    " WHERE i.shortlist_id=%s AND sub.status='PLACED'", (s["job_id"], s["pod_id"], s["id"]))
        placed = cur.fetchone()["n"]
        out.append({"id": s["id"], "job_id": s["job_id"], "job_title": s["job_title"], "unit": s["unit"], "pod_id": s["pod_id"],
                    "created_at": s["created_at"].isoformat(), "sent_at": s["sent_at"].isoformat() if s["sent_at"] else None,
                    "n_items": s["n_items"] - len(gone), "withdrawn": len(gone),
                    "answered": sum(1 for e in dec.values() if any(x["action"] for x in e)),
                    "decided": sum(1 for e in dec.values() if decided(e)), "placed": placed,
                    "reviewers": [{"audience": l["audience"], "link_id": l["id"], "status": l["status"], "delivery": l["delivery"]["status"],
                                   "answered": answered_by.get(l["id"], 0)} for l in links if l["status"] == "active" or l["id"] in answered_by],
                    "links": links})
    return out


def job_counts(cur, tenant, job_id: str) -> dict:
    """For the jobs list: `decided` = people every required reviewer answered for and whose submittal has not moved yet (the next step is due);
    `placed` = people placed for this job."""
    from ats_core import locks

    # All shortlists share job-wide numbering. Read it once, and pass the same refs to decisions.
    cur.execute("SELECT s.id, i.cv_id, d.candidate_id FROM shortlists s"
                " JOIN (SELECT shortlist_id, min(id) AS first_link FROM guest_links GROUP BY shortlist_id) l ON l.shortlist_id=s.id"
                " JOIN shortlist_items i ON i.shortlist_id=s.id JOIN cv_documents d ON d.id=i.cv_id"
                " WHERE s.job_id=%s ORDER BY l.first_link DESC, i.position", (job_id,))
    by_shortlist: dict[int, list[dict]] = {}
    for item in cur.fetchall():
        by_shortlist.setdefault(item["id"], []).append(item)
    refs = guestmod.job_refs(cur, tenant, job_id)
    required = required_reviewers(tenant)
    seen: set = set()
    answered = 0
    done: set = set()
    awaiting, waiting = 0, 0
    for sid, items in by_shortlist.items():
        current = {r["cv_id"]: refs[r["cv_id"]] for r in items if r["cv_id"] in refs}
        dec = decisions(cur, tenant, sid, cv_refs=current)
        gone = locks.withdrawn_on(cur, sid, tenant)
        items = [r for r in items if r["cv_id"] not in gone]
        items = [r for r in items if r["candidate_id"] is None or r["candidate_id"] not in seen]
        seen.update(r["candidate_id"] for r in items)
        if required:
            answered += sum(1 for r in items if any(e["action"] for e in dec.get(refs.get(r["cv_id"]), [])))
        done |= {r["candidate_id"] or f"cv-{r['cv_id']}" for r in items if decided(dec.get(refs.get(r["cv_id"]), []))}
        open_ = sum(1 for r in items if any(e["action"] is None and (required or e["link_status"] == "active") for e in dec.get(refs.get(r["cv_id"]), [])))
        awaiting += open_
        waiting += open_ > 0
    cur.execute("SELECT sub.candidate_id, sub.status FROM submittals sub JOIN jobs j ON j.id=sub.job_id"
                " WHERE sub.job_id=%s AND sub.pod_id IS NOT DISTINCT FROM j.pod_id", (job_id,))
    subs = cur.fetchall()
    return {"decided": len(done - {r["candidate_id"] for r in subs if r["status"] != "SUBMITTED"}),
            **({"answered": answered} if required else {}),
            "placed": sum(1 for r in subs if r["status"] == "PLACED"), "awaiting": awaiting, "waiting_shortlists": waiting}


def position(ports, job: dict | str) -> dict | None:
    """The position behind a job, from the position-budget port. None when the deployment has no such adapter.
    `job` is the job row (its source ref is the position the HCM knows) or, from older callers, the job id."""
    budget = getattr(ports, "budget", None)
    if budget is None:
        return None
    ref = handoff.position_ref(job) if isinstance(job, dict) else job
    b = budget.check(ref)
    return {"id": b.get("requisition_id", ref), "free": max(int(b.get("slots_free") or 0), 0), "slots": b.get("slots")}
