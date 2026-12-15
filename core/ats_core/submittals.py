"""Submittal state machine. Forward one step at a time: SUBMITTED > INTERVIEW_FINAL > OFFER_ACCEPTED > PLACED (each step takes its
data and needs every reviewer's approval: steps.py). WITHDRAWN and REJECTED from any non-terminal state. CANCELLED is set by the system
when another pod places the same person. Terminal states never move."""
from __future__ import annotations

FLOW = ("SUBMITTED", "INTERVIEW_FINAL", "OFFER_ACCEPTED", "PLACED")
EXITS = ("WITHDRAWN", "REJECTED")
TERMINAL = frozenset({"PLACED", "CANCELLED", *EXITS})
SETTABLE = frozenset({*FLOW, *EXITS})


def verdict(cur: str, new: str) -> str:
    """'noop' (same status again), 'ok', or a reason the move is illegal."""
    if new == cur:
        return "noop"
    if cur in TERMINAL:
        return f"{cur} is final; a {cur.lower()} submittal cannot move"
    if new in EXITS:
        return "ok"
    if new in FLOW and FLOW.index(new) == FLOW.index(cur) + 1:
        return "ok"
    if new in FLOW and FLOW.index(new) > FLOW.index(cur):
        return f"{cur} to {new} skips a step: next is {FLOW[FLOW.index(cur) + 1]}"
    return f"{cur} to {new} is not a legal move (forward only)"


def next_of(cur: str | None) -> str | None:
    """The one forward step from `cur`, or None when the submittal is final (or does not exist yet)."""
    if cur not in FLOW or cur in TERMINAL:
        return None
    return FLOW[FLOW.index(cur) + 1]
