from __future__ import annotations

from ats_core.views import LOCKERS, RANK_STATUS


def recompute(cur, candidate_id: int) -> str:
    cur.execute("SELECT status FROM submittals WHERE candidate_id=%s", (candidate_id,))
    best = "AVAILABLE"
    top = 0
    for r in cur.fetchall():
        st = LOCKERS.get(r["status"])
        if st and RANK_STATUS[st] > top:
            best, top = st, RANK_STATUS[st]
    cur.execute("UPDATE candidates SET global_lock_status=%s WHERE id=%s", (best, candidate_id))
    return best
