from __future__ import annotations

from ats_core.submittals import EXITS
from ats_core.views import LOCKERS, RANK_STATUS, STEP_OF_LOCK, blocking


def recompute(cur, candidate_id: int) -> str:
    cur.execute("SELECT status FROM candidate_submittals(%s)", (candidate_id,))  # past pod RLS: any pod's hold counts
    best = "AVAILABLE"
    top = 0
    for r in cur.fetchall():
        st = LOCKERS.get(r["status"])
        if st and RANK_STATUS[st] > top:
            best, top = st, RANK_STATUS[st]
    cur.execute("UPDATE candidates SET global_lock_status=%s WHERE id=%s", (best, candidate_id))
    return best


HARD = ("HARD_LOCKED", "PLACED")


def hold(cur, candidate_id) -> None:
    """Serialise every lock-changing write on one person: the candidate row first, then submittal rows (ordered by id).
    The same order everywhere means two pods racing on one person queue instead of deadlocking."""
    if candidate_id is not None:
        cur.execute("SELECT id FROM candidates WHERE id=%s FOR UPDATE", (candidate_id,))


def hold_for_submittal(cur, sid: int) -> None:
    cur.execute("SELECT candidate_id FROM submittals WHERE id=%s", (sid,))  # RLS: not yours reads as not found; the route says 404
    r = cur.fetchone()
    hold(cur, r and r["candidate_id"])


def held_elsewhere(cur, candidate_id: int, skip_ids=(), *, tenant=None, soft_pod: str | None = None) -> str | None:
    """The strongest lock another submittal of this person holds that keeps them from this pod: HARD_LOCKED or PLACED always,
    SOFT_LOCKED (a finalist) too when the tenant locks from the final interview.
    `soft_pod`: a finalist in that pod does not count (another job of the same pod). Read inside hold()."""
    hold_set = blocking(tenant)
    cur.execute("SELECT id, status, pod_id FROM candidate_submittals(%s)", (candidate_id,))
    worst = None
    for r in cur.fetchall():
        st = LOCKERS.get(r["status"])
        if r["id"] in skip_ids or st not in hold_set:
            continue
        if st not in HARD and soft_pod is not None and r["pod_id"] == soft_pod:
            continue
        if worst is None or RANK_STATUS[st] > RANK_STATUS[worst]:
            worst = st
    return worst


def move_blocked(cur, s: dict, status: str, tenant=None) -> dict | None:
    """The 409 body for a locking move (final interview, offer accepted, placed) when another pod already holds this person:
    a HARD lock or a placement, or, where the tenant locks from the final interview, a finalist. First finalist wins.
    None: the move may go ahead. Call after hold()."""
    if status not in LOCKERS:
        return None
    lk = held_elsewhere(cur, s["candidate_id"], (s["id"],), soft_pod=s["pod_id"], tenant=tenant)
    own = LOCKERS.get(s["status"])
    if lk is not None and own is not None and RANK_STATUS[own] >= RANK_STATUS[lk]:
        lk = None  # both held before the rule (old data, two finalists or two offers): the first to move on wins, the other is blocked
    if lk is None:
        return None
    return {"detail": "this person is no longer available: held for another job", "reason": "locked_elsewhere", "lock": {"status": lk}}


def _job_pod(cur, job_id: str) -> str | None:
    cur.execute("SELECT pod_id FROM jobs WHERE id=%s", (job_id,))
    return (cur.fetchone() or {}).get("pod_id")


def _job_state(cur, job_id: str) -> tuple[set[int], set[int]]:
    """Own submission ids and people whose review is closed for this job only."""
    cur.execute("SELECT id, candidate_id, status FROM submittals WHERE job_id=%s", (job_id,))
    rows = cur.fetchall()
    return {r["id"] for r in rows}, {r["candidate_id"] for r in rows if r["status"] in EXITS}


def send_blocked(cur, shortlist_id: int, job_id: str, tenant=None) -> dict | None:
    """The 409 body when a shortlist holds a person locked for another job: HARD_LOCKED or PLACED anywhere else, or a finalist
    in another pod where the tenant locks finalists. None: send may go."""
    cur.execute("SELECT d.id AS cv_id, d.candidate_id FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id "
                "WHERE i.shortlist_id=%s ORDER BY d.candidate_id", (shortlist_id,))
    rows = [r for r in cur.fetchall() if r["candidate_id"] is not None]
    for r in rows:
        hold(cur, r["candidate_id"])  # ascending, then re-read any exits committed while we waited
    own, closed = _job_state(cur, job_id)
    pod = _job_pod(cur, job_id)
    bad = []
    for r in rows:
        if r["candidate_id"] in closed or held_elsewhere(cur, r["candidate_id"], own, tenant=tenant, soft_pod=pod):
            bad.append(r["cv_id"])
    if not bad:
        return None
    return {"detail": f"{len(bad)} person(s) on this shortlist are no longer available", "reason": "locked", "cv_ids": bad}


def soft_elsewhere(cur, tenant, shortlist_id: int, job_id: str) -> list[int]:
    """CV ids on this shortlist in a final interview in another pod where that does not block (the tenant locks later).
    The send goes; the reply lists them in `notices` as {kind: "soft_locked", cv_ids}."""
    if "SOFT_LOCKED" in blocking(tenant):
        return []
    cur.execute("SELECT d.id AS cv_id, d.candidate_id FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id "
                "WHERE i.shortlist_id=%s AND d.candidate_id IS NOT NULL ORDER BY i.position", (shortlist_id,))
    rows = cur.fetchall()
    from ats_core.views import locks_for

    held = locks_for(cur, tenant, [r["candidate_id"] for r in rows], _job_pod(cur, job_id))
    return [r["cv_id"] for r in rows if (held.get(r["candidate_id"]) or {}).get("status") == "SOFT_LOCKED"]


WITHDRAWN_REASON = "no longer available"  # neutral: never the other team, job or client


def withdrawn_on(cur, shortlist_id: int, tenant=None) -> dict[int, dict]:
    """{cv_id: {at, reason}} for closed reviews and holds elsewhere. Releasing a hold restores only open reviews."""
    cur.execute("SELECT s.job_id, i.cv_id, d.candidate_id FROM shortlist_items i JOIN shortlists s ON s.id=i.shortlist_id "
                "JOIN cv_documents d ON d.id=i.cv_id WHERE i.shortlist_id=%s", (shortlist_id,))
    rows = [r for r in cur.fetchall() if r["candidate_id"] is not None]
    if not rows:
        return {}
    own, closed = _job_state(cur, rows[0]["job_id"])
    pod = _job_pod(cur, rows[0]["job_id"])
    steps = sorted(STEP_OF_LOCK[st] for st in blocking(tenant))
    out = {}
    for r in rows:
        if r["candidate_id"] in closed or held_elsewhere(cur, r["candidate_id"], own, tenant=tenant, soft_pod=pod):
            if r["candidate_id"] in closed:
                cur.execute("SELECT max(ts) AS at FROM events WHERE name='submittal.moved' AND props->>'candidate_id'=%s "
                            "AND props->>'job_id'=%s AND props->>'to'=ANY(%s)", (str(r["candidate_id"]), rows[0]["job_id"], list(EXITS)))
            else:
                cur.execute("SELECT max(ts) AS at FROM events WHERE name='submittal.moved' AND props->>'candidate_id'=%s "
                            "AND props->>'to' = ANY(%s)", (str(r["candidate_id"]), steps))
            at = (cur.fetchone() or {}).get("at")
            out[r["cv_id"]] = {"at": at.isoformat() if at else None, "reason": WITHDRAWN_REASON}
    return out


def mask_withdrawn(cur, tenant, link: dict, profiles: list[dict]) -> list[dict]:
    """Guest payload: a withdrawn person is a placeholder {ref, withdrawn: true}, no profile data. One candidate.withdrawn
    event per (link, person), the first time the link shows the placeholder."""
    from ats_core.guest import cv_refs
    from ats_core.telemetry.events import emit

    gone = withdrawn_on(cur, link["shortlist_id"], tenant)
    if not gone:
        return profiles
    refs = {ref for cv, ref in cv_refs(cur, tenant, link["shortlist_id"]).items() if cv in gone}
    for ref in sorted(refs):
        cur.execute("SELECT 1 FROM events WHERE name='candidate.withdrawn' AND props->>'link_id'=%s AND props->>'ref'=%s LIMIT 1",
                    (str(link["id"]), ref))
        if cur.fetchone() is None:
            emit(cur, "candidate.withdrawn", {"link_id": link["id"], "ref": ref}, actor="system")
    return [{"ref": p["ref"], "withdrawn": True} if p.get("ref") in refs else p for p in profiles]


def answer_blocked(cur, tenant, link: dict, ref) -> dict | None:
    """Take the person's row lock before a guest answer is stored; refuse (409 body) when they are withdrawn from this link.
    An answer that committed before a placement stays in the log; one after it is refused, never stored."""
    from ats_core.guest import cv_refs

    cv = next((c for c, r in cv_refs(cur, tenant, link["shortlist_id"]).items() if r == ref), None)
    if cv is None:
        return None  # record_answer says "unknown profile"
    cur.execute("SELECT candidate_id FROM cv_documents WHERE id=%s", (cv,))
    r = cur.fetchone()
    hold(cur, r and r["candidate_id"])
    if cv in withdrawn_on(cur, link["shortlist_id"], tenant):
        return {"detail": "this person is no longer available", "reason": "withdrawn"}
    return None


def released(cur, tenant, s: dict, status: str, now: str) -> None:
    """A submittal that held a person left the flow (REJECTED or WITHDRAWN) and nothing else holds them: they are free in every
    pod again. One `lock.released` event. `now` is the person's lock after recompute()."""
    was = LOCKERS.get(s["status"])
    if was not in blocking(tenant) or status not in ("REJECTED", "WITHDRAWN") or now in blocking(tenant):
        return
    from ats_core.telemetry.events import emit

    emit(cur, "lock.released", {"candidate_id": s["candidate_id"], "job_id": s["job_id"], "from": s["status"], "lock_status": was})
