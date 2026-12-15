"""Hand-offs: what happens downstream when a person is placed. Shared core; which systems receive the hire is adapter and config only.

On PLACED (`place`):
- the hire is bound to its position when the deployment has a position-budget port that can bind (one slot taken, idempotent);
- one signed hire event goes on the outbox for the hire-event port (payroll, an ERP). It carries the facts the receiver needs to match
  its own records: the requisition or demand ref (the job's source ref, else the job id), the person's ref (the engineer's bench ref
  when there is one, else `CAND-{id}`), job, unit, pod, submittal and the placed-at time. Interview, start and offer facts ride along
  only when the submittal holds them and the receiving port asks for them (`wants`, by key prefix). No name, email or phone.

`rows` is the hand-off list: one row per placed person with the outbox state (sent, held, failed, queued), tries, time and the
downstream system's own reference. `set_lock` drives a port's demo lock (the Inspector fault named by the port's `lock_fault`).
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from ats_core import outbox, views

KIND, PORT = "placement", "HireEventPort"
FACT_PREFIXES = ("interview_", "start_", "offer_")  # optional submittal facts, read when present (another builder adds them)
DEFAULT_WANTS = ("start_",)


def key(candidate_id: int, submittal_id: int) -> str:
    return f"placement-{candidate_id}-{submittal_id}"


def position_ref(job: dict) -> str:
    """The id the downstream systems know this job by: the requisition or demand it was imported from, else the ATS job id."""
    return job.get("source_ref") or job["id"]


def _plain(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def system_name(ports) -> str | None:
    hire = getattr(ports, "hire", None)
    return getattr(hire, "name", None) if hire is not None else None


def _engineer_ref(cur, ports, candidate_id: int) -> str | None:
    """The bench supplier's own id for this person (an engineer rolling off), matched by the CV file the roll-off came with."""
    bench = getattr(ports, "bench", None)
    if bench is None:
        return None
    by_file = {b.get("file"): b.get("external_id") for b in bench.list_rolloffs() if b.get("file") and b.get("external_id")}
    if not by_file:
        return None
    cur.execute("SELECT filename FROM cv_documents WHERE candidate_id=%s AND filename = ANY(%s) ORDER BY id DESC LIMIT 1",
                (candidate_id, list(by_file)))
    r = cur.fetchone()
    return by_file.get(r["filename"]) if r else None


def hire_event(cur, ports, sub: dict, job: dict, placed_at: dt.datetime | None = None) -> dict:
    """The hire event's payload (without `schema` and `event_id`, which the outbox adds)."""
    hire = getattr(ports, "hire", None)
    wants = tuple(getattr(hire, "wants", DEFAULT_WANTS) or ())
    eng = _engineer_ref(cur, ports, sub["candidate_id"])
    ref = position_ref(job)
    ev = {"candidate_id": sub["candidate_id"], "person_ref": eng or f"CAND-{sub['candidate_id']}", "submittal_id": sub["id"],
          "requisition_id": ref, "position_id": ref, "job_id": job["id"], "job_title": job.get("title"), "unit": job.get("unit"),
          "pod_id": sub.get("pod_id"), "placed_at": (placed_at or dt.datetime.now(dt.UTC)).isoformat()}
    if eng:
        ev["engineer_ref"] = eng
    facts = {k: _plain(v) for k, v in sub.items() if k.startswith(FACT_PREFIXES) and v is not None}
    if not any(k.startswith("start_") for k in facts) and job.get("source_ref"):
        src = getattr(ports, "job_source", None)
        item = src.get(job["source_ref"]) if src is not None else None
        if item and item.get("start_date"):
            facts["start_date"] = item["start_date"]  # the demand's own start date, when the submittal has none
    ev.update({k: v for k, v in facts.items() if k.startswith(wants)})
    return ev


def place(cur, ports, sub: dict) -> str:
    """A person was placed (or PLACED was repeated): bind the position, queue the hire event. Both are no-ops the second time.
    Returns the outbox key."""
    job = views.get_job(cur, sub["job_id"]) or {"id": sub["job_id"]}
    k = key(sub["candidate_id"], sub["id"])
    ev = hire_event(cur, ports, sub, job)
    budget = getattr(ports, "budget", None)
    if budget is not None and hasattr(budget, "bind"):
        budget.bind(position_ref(job), {"event_id": k, **{x: ev[x] for x in ("person_ref", "job_id", "unit", "placed_at")}})
    outbox.enqueue(cur, KIND, PORT, ev, k)
    return k


# ---- the hand-off list ------------------------------------------------------------------------------
def state_of(r: dict, held: bool) -> str:
    if r["status"] == "sent":
        return "sent"
    if r["status"] == "dead":
        return "failed"
    return "held" if r["attempts"] > 0 or held else "queued"


def rows(cur, tenant, ports) -> dict:
    """Placed people the caller can see (submittal and job RLS), newest first, with what the downstream system did with each."""
    from ats_core import pool  # local: pool reads views at import

    hire = getattr(ports, "hire", None)
    held = bool(hire.held()) if hire is not None and hasattr(hire, "held") else False
    locked = bool(hire.locked()) if hire is not None and hasattr(hire, "locked") else held
    cur.execute(
        "SELECT o.id, o.status, o.attempts, o.last_error, o.created_at, o.tried_at, o.done_at, o.receipt, o.payload,"
        " s.id AS submittal_id, s.candidate_id, s.job_id, s.pod_id, j.title AS job_title, j.source_ref, c.id AS cid, c.display_name"
        " FROM submittals s JOIN jobs j ON j.id=s.job_id JOIN candidates c ON c.id=s.candidate_id"
        " JOIN outbox o ON o.idempotency_key = 'placement-' || s.candidate_id || '-' || s.id"
        " WHERE s.status='PLACED' ORDER BY o.id DESC LIMIT 200")
    items = []
    for r in cur.fetchall():
        st = state_of(r, held)
        at = r["done_at"] if st == "sent" else r["tried_at"] if st in ("held", "failed") and r["tried_at"] else r["created_at"]
        p = r["payload"] or {}
        items.append({"id": r["id"], "submittal_id": r["submittal_id"], "candidate_id": r["candidate_id"],
                      "who": pool._ref(tenant, {"id": r["cid"], "display_name": r["display_name"]}),
                      "job_id": r["job_id"], "job_title": r["job_title"], "pod_id": r["pod_id"],
                      "position_ref": p.get("position_id") or r["source_ref"] or r["job_id"], "person_ref": p.get("person_ref"),
                      "system": system_name(ports), "state": st, "attempts": r["attempts"],
                      "at": (at or r["created_at"]).isoformat(), "ref": r["receipt"],
                      "error": r["last_error"] if st != "sent" else None})
    counts = {s: sum(1 for i in items if i["state"] == s) for s in ("sent", "held", "failed", "queued")}
    src = getattr(ports, "job_source", None)
    return {"system": system_name(ports), "source": getattr(src, "name", None), "locked": locked, "counts": counts, "items": items}


def visible(cur, outbox_id: int) -> dict | None:
    """The outbox row behind a hand-off the caller can see (RLS on submittals and jobs), else None."""
    cur.execute("SELECT o.id, o.status, o.idempotency_key FROM outbox o JOIN submittals s"
                " ON o.idempotency_key = 'placement-' || s.candidate_id || '-' || s.id JOIN jobs j ON j.id=s.job_id"
                " WHERE o.id=%s AND o.kind=%s AND s.status='PLACED'", (outbox_id, KIND))
    return cur.fetchone()


# ---- demo lock --------------------------------------------------------------------------------------
def lock_fault(ports) -> str | None:
    """The Inspector fault name that locks this deployment's hire-event receiver, if it has one."""
    hire = getattr(ports, "hire", None)
    return getattr(hire, "lock_fault", None) if hire is not None and hasattr(hire, "set_lock") else None


def lock_on(ports) -> str | None:
    """That fault name while the lock is on, else None."""
    f = lock_fault(ports)
    hire = getattr(ports, "hire", None)
    return f if f and hire.locked() else None


def set_lock(cur, ports, on: bool) -> list[str]:
    """Lock or release the receiver. A release makes the held hire events due now; returns their keys for an immediate delivery."""
    hire = getattr(ports, "hire", None)
    if hire is None or not hasattr(hire, "set_lock"):
        return []
    was = bool(hire.locked())
    hire.set_lock(on)
    return outbox.due_now(cur, PORT, KIND) if was and not on else []


def clear(ports) -> None:
    """Demo reset: the mock receivers forget what they got, locks off."""
    for p in (getattr(ports, "budget", None), getattr(ports, "hire", None)):
        if p is not None and hasattr(p, "clear"):
            p.clear()
