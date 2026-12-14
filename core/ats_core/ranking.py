"""Tenant rules applied after scoring. Generic: driven by tenant config `rules`, never by tenant id."""
from __future__ import annotations


def _get(d, path: str):
    cur = d
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def fact_matches(fact: dict, cond: dict) -> bool:
    for k, want in cond.items():
        if k == "kind":
            if fact.get("kind") != want:
                return False
            continue
        got = _get(fact, k)
        if got is None:
            return False
        if str(got).lower() != str(want).lower():
            return False
    return True


def apply_rules(rows: list[dict], facts_by_cv: dict[int, list[dict]], rules: list[dict]) -> list[dict]:
    """Annotate rows (flags, bucket cap) and record never_rank_first marks. Returns rows (mutated)."""
    for r in rows:
        r["_never_first"] = False
        for rule in rules:
            cond = rule.get("when_fact") or {}
            if not any(fact_matches(f, cond) for f in facts_by_cv.get(r["cv_id"], [])):
                continue
            if rule.get("flag") and rule["flag"] not in r["flags"]:
                r["flags"].append(rule["flag"])
            cap = rule.get("cap_bucket")
            if cap == "good" and r["bucket"] == "best_fit":
                r["bucket"] = "good"
            cap_band = rule.get("cap_band")
            if cap_band and r["band"] < cap_band:  # "A" < "B": A is the better band
                r["band"] = cap_band
                r["bucket"] = "good" if cap_band == "B" else r["bucket"]
                if rule.get("cap_note"):
                    r["reason"] = f"{r['reason']} · {rule['cap_note']}"
            if rule.get("never_rank_first"):
                r["_never_first"] = True
    return rows


def order(rows: list[dict]) -> list[dict]:
    """Sort by score; inside an equal shown score, by the unfloored checklist points (`_tie`; the shown score never changes). A
    never_rank_first row is pushed below the first row that is not marked."""
    rows = sorted(rows, key=lambda r: (r["band"], -r["score"], -r.get("_tie", 0.0), r["display_name"], r["cv_id"]))  # band first: caps and overrides drive the order
    j = next((i for i, r in enumerate(rows) if not r.get("_never_first")), None)
    if j is not None and j > 0:
        rows.insert(0, rows.pop(j))
    return rows
