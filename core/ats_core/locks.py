from __future__ import annotations

from ats_core.views import LOCKERS, RANK_STATUS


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


def held_elsewhere(cur, candidate_id: int, skip_ids=(), pod_id: str | None = None) -> str | None:
    """HARD_LOCKED or PLACED if another submittal of this person holds it (another pod's, when pod_id is given). Read inside hold()."""
    cur.execute("SELECT id, status, pod_id FROM candidate_submittals(%s)", (candidate_id,))
    worst = None
    for r in cur.fetchall():
        st = LOCKERS.get(r["status"])
        if r["id"] in skip_ids or st not in HARD or (pod_id is not None and r["pod_id"] == pod_id):
            continue
        if worst is None or RANK_STATUS[st] > RANK_STATUS[worst]:
            worst = st
    return worst


def move_blocked(cur, s: dict, status: str) -> dict | None:
    """The 409 body for a locking move (final interview, offer accepted, placed) when another pod already holds a HARD lock
    or a placement on this person. Soft locks coexist. None: the move may go ahead. Call after hold()."""
    if status not in LOCKERS:
        return None
    lk = held_elsewhere(cur, s["candidate_id"], (s["id"],), s["pod_id"])
    if lk == "HARD_LOCKED" and status == "PLACED" and LOCKERS.get(s["status"]) == "HARD_LOCKED":
        lk = None  # two offers held before this rule (old data): the first to place wins, the other is cancelled
    if lk is None:
        return None
    return {"detail": "this person is no longer available: another team holds them", "reason": "locked_elsewhere", "lock": {"status": lk}}


def send_blocked(cur, shortlist_id: int, job_id: str) -> dict | None:
    """The 409 body when a shortlist holds a person HARD_LOCKED or PLACED by a submittal for another job. None: send may go."""
    cur.execute("SELECT d.id AS cv_id, d.candidate_id FROM shortlist_items i JOIN cv_documents d ON d.id=i.cv_id "
                "WHERE i.shortlist_id=%s ORDER BY d.candidate_id", (shortlist_id,))
    rows = [r for r in cur.fetchall() if r["candidate_id"] is not None]
    cur.execute("SELECT id FROM submittals WHERE job_id=%s", (job_id,))
    own = {r["id"] for r in cur.fetchall()}
    bad = []
    for r in rows:
        hold(cur, r["candidate_id"])  # same order as the status move: candidate rows, ascending
        if held_elsewhere(cur, r["candidate_id"], own):
            bad.append(r["cv_id"])
    if not bad:
        return None
    return {"detail": f"{len(bad)} person(s) on this shortlist are no longer available", "reason": "locked", "cv_ids": bad}


WITHDRAWN_REASON = "no longer available"  # neutral: never the other team, job or client


def withdrawn_on(cur, shortlist_id: int) -> dict[int, dict]:
    """{cv_id: {at, reason}} for people on this shortlist HARD_LOCKED or PLACED through a submittal for another job.
    Derived from the submittals (no stored flag): a lock that is released un-withdraws the person."""
    cur.execute("SELECT s.job_id, i.cv_id, d.candidate_id FROM shortlist_items i JOIN shortlists s ON s.id=i.shortlist_id "
                "JOIN cv_documents d ON d.id=i.cv_id WHERE i.shortlist_id=%s", (shortlist_id,))
    rows = [r for r in cur.fetchall() if r["candidate_id"] is not None]
    if not rows:
        return {}
    cur.execute("SELECT id FROM submittals WHERE job_id=%s", (rows[0]["job_id"],))
    own = {r["id"] for r in cur.fetchall()}
    out = {}
    for r in rows:
        if held_elsewhere(cur, r["candidate_id"], own):
            cur.execute("SELECT max(ts) AS at FROM events WHERE name='submittal.moved' AND props->>'candidate_id'=%s "
                        "AND props->>'to' IN ('OFFER_ACCEPTED','PLACED')", (str(r["candidate_id"]),))
            at = (cur.fetchone() or {}).get("at")
            out[r["cv_id"]] = {"at": at.isoformat() if at else None, "reason": WITHDRAWN_REASON}
    return out


def mask_withdrawn(cur, tenant, link: dict, profiles: list[dict]) -> list[dict]:
    """Guest payload: a withdrawn person is a placeholder {ref, withdrawn: true}, no profile data. One candidate.withdrawn
    event per (link, person), the first time the link shows the placeholder."""
    from ats_core.guest import cv_refs
    from ats_core.telemetry.events import emit

    gone = withdrawn_on(cur, link["shortlist_id"])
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
    if cv in withdrawn_on(cur, link["shortlist_id"]):
        return {"detail": "this person is no longer available", "reason": "withdrawn"}
    return None
