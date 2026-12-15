"""Short cache for the read routes the web polls (jobs, shortlists, metrics).

Why: each of these re-ranks a job's whole pool, which costs seconds of CPU on the node. A page that polls them from a few tabs
then asks faster than one worker can answer, requests queue, and the API stops answering anybody (live outage, 15 Dec 2026).
With this, N identical reads cost one compute: the answer is reused until any write (`bump()`) or until TTL_S passes, and
identical reads that arrive together wait for the first instead of computing again.

Keyed by path, query, role and pod, so nobody is served another role's or pod's view. Only 200 replies are kept.
`ATS_READ_CACHE_S=0` turns it off.
"""
from __future__ import annotations

import asyncio
import os
import re
import time

from starlette.requests import Request
from starlette.responses import Response

PATHS = re.compile(r"^/api/(jobs|shortlists(/\d+)?|inspector/metrics)$")
MAX_ENTRIES = 256
_version = 0


def bump() -> None:
    """Something changed: every kept answer is stale. Called after each non-GET request, on every event and by the outbox."""
    global _version
    _version += 1


def ttl_s() -> float:
    try:
        return max(0.0, float(os.environ.get("ATS_READ_CACHE_S", "20")))
    except ValueError:
        return 20.0


class ReadCache:
    def __init__(self) -> None:
        self.kept: dict[tuple, tuple[int, float, bytes, str]] = {}
        self.locks: dict[tuple, asyncio.Lock] = {}

    def get(self, key: tuple) -> Response | None:
        hit = self.kept.get(key)
        if hit and hit[0] == _version and hit[1] > time.monotonic():
            return Response(hit[2], media_type=hit[3], headers={"X-Read-Cache": "hit"})
        return None

    def put(self, key: tuple, version: int, ttl: float, body: bytes, media_type: str) -> None:
        if len(self.kept) >= MAX_ENTRIES:
            now = time.monotonic()
            self.kept = {k: v for k, v in self.kept.items() if v[0] == _version and v[1] > now}
            if len(self.kept) >= MAX_ENTRIES:
                self.kept.clear()
            self.locks = {k: v for k, v in self.locks.items() if v.locked()}
        self.kept[key] = (version, time.monotonic() + ttl, body, media_type)

    async def serve(self, request: Request, call_next, who: tuple) -> Response:
        if request.method != "GET":
            try:
                return await call_next(request)
            finally:
                bump()  # after the handler, so the change is committed before anybody caches a new answer
        ttl = ttl_s()
        if not ttl or not PATHS.match(request.url.path):
            return await call_next(request)
        key = (request.url.path, request.url.query, *who)
        hit = self.get(key)
        if hit:
            return hit
        async with self.locks.setdefault(key, asyncio.Lock()):
            hit = self.get(key)  # the read we waited for has just filled it
            if hit:
                return hit
            version = _version
            resp = await call_next(request)
            if resp.status_code != 200:
                return resp
            it = getattr(resp, "body_iterator", None)  # a streamed reply from the stack below; a plain Response already has .body
            body = b"".join([chunk async for chunk in it]) if it is not None else resp.body
            media = resp.headers.get("content-type", "application/json")
            self.put(key, version, ttl, body, media)
            return Response(body, media_type=media, headers={"X-Read-Cache": "miss"})
