"""Deterministic in-process memo for pure read-side work: a score from a stored extraction, an integrity report, a blind profile.

Keyed by a digest of every input (the stored extraction, the job's criteria, the CV lines, weights, today's date, ...), so a change
to any of them is a new key and the old answer is never served: nothing to invalidate, nothing time-based. Bounded (least recently
used goes first). Values are kept as JSON text or as objects the callers never change, and each hit is handed out as a fresh copy
where callers add keys to it.

Why: the list, the jobs page, Shortlists, the pool and the guest page re-scored every CV on every read (seconds of CPU on the
one-worker node). One process per tenant, so one memo per tenant.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any


def digest(*parts: Any) -> str:
    """Stable digest of JSON-able parts (dict key order does not matter)."""
    s = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.blake2b(s.encode("utf-8"), digest_size=20).hexdigest()


class Memo:
    def __init__(self, maxsize: int = 2048) -> None:
        self.maxsize = maxsize
        self.kept: OrderedDict[str, Any] = OrderedDict()
        self.lock = threading.Lock()
        self.hits = self.misses = 0

    def lookup(self, key: str) -> Any | None:
        """Probe before batching expensive inputs for the misses."""
        with self.lock:
            if key not in self.kept:
                return None
            self.kept.move_to_end(key)
            self.hits += 1
            return self.kept[key]

    def get(self, key: str, make: Callable[[], Any]) -> Any:
        with self.lock:
            if key in self.kept:
                self.kept.move_to_end(key)
                self.hits += 1
                return self.kept[key]
        val = make()  # outside the lock: two threads may both compute a miss; the answers are equal
        with self.lock:
            self.misses += 1
            self.kept[key] = val
            self.kept.move_to_end(key)
            while len(self.kept) > self.maxsize:
                self.kept.popitem(last=False)
        return val

    def clear(self) -> None:
        with self.lock:
            self.kept.clear()
            self.hits = self.misses = 0
