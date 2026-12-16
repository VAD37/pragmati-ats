"""Link security: what a review link may do, who used it, and how to replace it. Mounted by app.py with one line.

- Access log (`link_access`, migration 122): every guest open and answer with its time, result (ok / expired / revoked / refused),
  a coarse client label (browser family and OS) and a salted hash of the client IP. Never the token, never the raw IP.
- Scope on every link the recruiter side reads: `{shortlist_id, audience, view: blind|named, actions}`; `actions` is empty once the
  link is dead. Plus `opens`, `first_opened_at`, `last_opened_at`, `blocked` (attempts refused after revoke, expiry or out of scope).
- Guard for the guest routes: a token of the wrong shape is unknown without a database read; the hash is compared in constant time;
  an IP that keeps guessing unknown tokens gets 429; every guest reply carries no-store, no-referrer and noindex headers;
  the uvicorn access log never prints a token (`/g/<token>` and `/api/guest/<token>` are rewritten).
- Reissue: `POST /api/links/{id}/reissue` revokes a reviewer's link and mails a new one to the same audience and address through the
  same outbox path as a send. The old key is dead in the same transaction; the reviewer's answers carry over to the new link.
- Audit export for the CISO: `GET /api/shortlists/{sid}/link-audit.csv`, one row per link event. No token, masked address,
  people by alias only.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import logging
import os
import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from ats_core import flow, identity, readcache, security
from ats_core import guest as guestmod
from ats_core.db import J
from ats_core.telemetry import emit

GUEST_PREFIXES = ("/api/guest/", "/g/")
GUEST_HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"}
TOKEN_IN_PATH = re.compile(r"(/g/|/api/guest/)[^/?#\s\"']+")
ACTIONS = ("read", "answer")
WINDOWS = (24, 48, 72)
CLIENT_MAX = 40
AUDIT_COLUMNS = ("time", "event", "link_id", "audience", "address", "actor", "result", "client", "ip_tag", "person")


# ---- client facts ------------------------------------------------------------------------------------
_BOTS = ("bot", "crawler", "spider", "preview", "curl", "wget", "python", "httpx", "go-http", "java/", "okhttp", "headless",
         "facebookexternalhit", "skypeuripreview", "slack", "whatsapp", "postman")


def client_label(ua: str | None) -> str:
    """'Chrome · Windows', 'Safari · iOS', 'Script or bot'. Coarse on purpose: no version, no device model."""
    u = (ua or "").lower()
    if not u:
        return "Unknown"
    if any(b in u for b in _BOTS):
        return "Script or bot"
    fam = ("Edge" if "edg/" in u or "edge/" in u else "Opera" if "opr/" in u or "opera" in u else "Firefox" if "firefox" in u or "fxios" in u
           else "Chrome" if "chrome" in u or "crios" in u or "chromium" in u else "Safari" if "safari" in u else "Other")
    osn = ("iOS" if "iphone" in u or "ipad" in u else "Android" if "android" in u else "Windows" if "windows" in u
           else "macOS" if "mac os" in u or "macintosh" in u else "ChromeOS" if "cros" in u else "Linux" if "linux" in u else "")
    return f"{fam} · {osn}"[:CLIENT_MAX] if osn else fam


def ip_tag(ip: str | None) -> str:
    """A salted hash of the client IP (HMAC with the app secret), 12 hex: the same IP reads the same within a deployment."""
    return hmac.new(security._key(), f"link-ip:{ip or '?'}".encode(), hashlib.sha256).hexdigest()[:12]


def mask_address(addr: str | None) -> str:
    if not addr or "@" not in addr:
        return ""
    local, domain = addr.rsplit("@", 1)
    return f"{local[:1]}***@{domain}"


def record(cur, link_id: int, kind: str, result: str, request: Request | None, ref: str | None = None) -> None:
    ua = request.headers.get("user-agent") if request is not None else None
    ip = security.client_ip(request) if request is not None else None
    cur.execute("INSERT INTO link_access(link_id, kind, result, client, ip_tag, ref, actor_subject) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (link_id, kind, result, client_label(ua), ip_tag(ip), ref if isinstance(ref, str) else None, identity.SUBJECT.get()))
    readcache.bump()  # opens and blocked tries show on the next Shortlists read


def record_apart(db, link_id: int, kind: str, result: str, request: Request | None, ref: str | None = None) -> None:
    """Record in a transaction of its own: the request's own transaction is about to roll back (a 410 or a refused answer)."""
    with db.tx("admin") as cur:
        record(cur, link_id, kind, result, request, ref)


# ---- scope and use, on the links the recruiter side reads --------------------------------------------
def scope(row: dict) -> dict:
    live = guestmod.link_status(row) == "active"
    return {"shortlist_id": row["shortlist_id"], "audience": row.get("audience"), "view": "blind" if row["blind"] else "named",
            "actions": list(ACTIONS) if live else []}


def usage(cur, ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    cur.execute("SELECT link_id, count(*) FILTER (WHERE kind='open' AND result='ok') AS opens,"
                " min(at) FILTER (WHERE kind='open' AND result='ok') AS first_at, max(at) FILTER (WHERE kind='open' AND result='ok') AS last_at,"
                " count(*) FILTER (WHERE result <> 'ok') AS blocked FROM link_access WHERE link_id = ANY(%s) GROUP BY link_id", (ids,))
    return {r["link_id"]: r for r in cur.fetchall()}


def decorate(cur, rows: list[dict], links: list[dict]) -> list[dict]:
    """Add scope, opens, first/last open and blocked attempts to public links (same order as `rows`)."""
    use = usage(cur, [r["id"] for r in rows])
    out = []
    for r, l in zip(rows, links, strict=True):
        u = use.get(r["id"]) or {}
        iso = lambda v: v.isoformat() if v else None
        out.append({**l, "scope": scope(r), "opens": int(u.get("opens") or 0), "first_opened_at": iso(u.get("first_at")),
                    "last_opened_at": iso(u.get("last_at")), "blocked": int(u.get("blocked") or 0), "replaces": r.get("replaces")})
    return out


# ---- guest-route guard ---------------------------------------------------------------------------------
class Guard:
    """Per-IP limits on the guest routes: `misses` unknown tokens per window, then every guest call from that IP is 429 until the
    window rolls; `calls` bounds all guest calls (the guest page builds profiles: not free)."""

    def __init__(self, misses: int = 20, per_s: float = 600, calls: int = 120, calls_per_s: float = 60):
        self.misses, self.calls = security.RateLimit(misses, per_s), security.RateLimit(calls, calls_per_s)

    def check(self, request: Request) -> str:
        ip = security.client_ip(request)
        if self.misses.full(ip) or not self.calls.allow(ip):
            raise HTTPException(429, "too many requests: wait a few minutes")
        return ip

    def link(self, db, token: str, kind: str, request: Request) -> dict:
        """The live link for this token, or 404 (unknown, counted as a miss) / 410 (dead, logged on the link) / 429."""
        ip = self.check(request)
        with db.tx("admin") as cur:  # token-authenticated; no recruiter role involved
            row = guestmod.find(cur, token)
            if row is not None:
                identity.require_recipient(cur, request, row)
            status = guestmod.link_status(row) if row else None
            info = None
            if row is not None and status != "active":
                record(cur, row["id"], kind, status, request)
                info = guestmod.gone_info(cur, row)
        if row is None:
            self.misses.allow(ip)
            raise HTTPException(404, "link not found")
        if info is not None:
            raise HTTPException(410, info)
        return row


def redact(text: str) -> str:
    return TOKEN_IN_PATH.sub(lambda m: m.group(1) + "<token>", text)


class TokenLogFilter(logging.Filter):
    """uvicorn.access logs `"GET /api/guest/<token> HTTP/1.1" 200`: rewrite the token before the line is written."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: redact(v) if isinstance(v, str) else v for k, v in record.args.items()}
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        return True


def install_log_filter() -> None:
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, TokenLogFilter) for f in lg.filters):
            lg.addFilter(TokenLogFilter())


def public_base(request: Request) -> str:
    """The origin a mailed link points at: PUBLIC_URL, else the browser's Origin only when it names this host, else the request URL.
    A client-chosen Origin never puts another host into a reviewer's mail."""
    if os.environ.get("PUBLIC_URL"):
        return os.environ["PUBLIC_URL"]
    origin = request.headers.get("origin") or ""
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip().lower()
    try:
        o = urlsplit(origin)
    except ValueError:
        o = None
    if o and o.scheme in ("http", "https") and o.netloc and o.netloc.lower() == host:
        return f"{o.scheme}://{o.netloc}"
    return str(request.base_url)


# ---- revoke and reissue --------------------------------------------------------------------------------
def scrub_mail(cur, link_id: int) -> int:
    """A dead link's mail that has not gone out never goes out, and its key leaves the outbox row."""
    cur.execute("UPDATE outbox SET payload = payload - 'url' - 'body' - 'html', status='dead', last_error='link revoked'"
                " WHERE kind=%s AND status <> 'sent' AND payload->>'link_id' = %s", (flow.MAIL_KIND, str(link_id)))
    return cur.rowcount


def window_of(row: dict, default: int = 72) -> int:
    h = (row["expires_at"] - row["created_at"]).total_seconds() / 3600 if row.get("created_at") else default
    return min(WINDOWS, key=lambda w: abs(w - h))


class ReissueError(ValueError):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def reissue(cur, old: dict, job: dict, hours: int, base_url: str, actor: str, *, tenant, ports) -> tuple[dict, str]:
    """Revoke `old` and make a new link for the same reviewer, queued on the outbox like a send. Returns (link with url and token, outbox key)."""
    if not old.get("audience") or not old.get("email"):
        raise ReissueError(409, "this link was made without a reviewer address")
    cur.execute("SELECT 1 FROM guest_links WHERE shortlist_id=%s AND lower(audience)=lower(%s) AND id > %s LIMIT 1",
                (old["shortlist_id"], old["audience"], old["id"]))
    if cur.fetchone():
        raise ReissueError(409, "a newer link exists for this reviewer")
    sid = old["shortlist_id"]
    cur.execute("UPDATE guest_links SET revoked=true WHERE id=%s", (old["id"],))
    scrub_mail(cur, old["id"])
    emit(cur, "link.revoked", {"link_id": old["id"], "shortlist_id": sid, "reissued": True}, actor=actor)
    kw = list(old.get("keyword_cv_ids") or [])
    new = guestmod.new_link(cur, sid, hours, old["blind"], kw, old["audience"], old["email"])
    cur.execute("UPDATE guest_links SET replaces=%s, rescored_note=%s WHERE id=%s",
                (old["id"], None if old.get("rescored_note") is None else J(old["rescored_note"]), new["id"]))
    # the reviewer keeps what they already answered: same history, now on the new key
    cur.execute("INSERT INTO guest_answers(link_id, ref, action, reason, created_at) SELECT %s, ref, action, reason, created_at"
                " FROM guest_answers WHERE link_id=%s ORDER BY id", (new["id"], old["id"]))
    cur.execute("SELECT count(*) AS n FROM shortlist_items WHERE shortlist_id=%s", (sid,))
    n_items = cur.fetchone()["n"]
    key = flow.queue_mail(cur, new, job, n_items, base_url, tenant=tenant, ports=ports)
    emit(cur, "link.reissued", {"link_id": new["id"], "old_link_id": old["id"], "shortlist_id": sid, "job_id": job["id"],
                                "audience": old["audience"], "expiry_hours": hours}, actor=actor)
    return new, key


# ---- the CISO's audit export ---------------------------------------------------------------------------
def audit_rows(cur, shortlist_id: int, now: datetime | None = None) -> list[dict]:
    """One row per link event on a shortlist, oldest first: sent, delivered, opened, answered, reminded, revoked, expired.
    Opens and answers come from link_access (with result and client); the rest from the link row and the event log."""
    now = now or datetime.now(UTC)
    rows = flow.link_rows(cur, shortlist_id)
    if not rows:
        return []
    by = {r["id"]: r for r in rows}
    ids = [str(i) for i in by]
    cur.execute("SELECT name, ts, actor, props FROM events WHERE name IN ('guest.link_sent', 'link.reissued', 'link.reminded', 'link.revoked')"
                " AND (props->>'link_id' = ANY(%s) OR (name='guest.link_sent' AND props->>'shortlist_id' = %s)) ORDER BY id",
                (ids, str(shortlist_id)))
    evs = cur.fetchall()
    sender: dict[int, str] = {}
    for e in evs:
        if e["name"] == "guest.link_sent":
            for i in e["props"].get("link_ids") or [e["props"].get("link_id")]:
                sender.setdefault(i, e["actor"])
        elif e["name"] == "link.reissued":
            sender[e["props"].get("link_id")] = e["actor"]
    out = []

    def add(at, event, l, actor="", result="ok", client="", tag="", person=""):
        out.append({"time": at.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"), "event": event, "link_id": l["id"],
                    "audience": l.get("audience") or "", "address": mask_address(l.get("email")), "actor": actor or "", "result": result,
                    "client": client, "ip_tag": tag, "person": person or "", "_at": at})

    revoked_at: dict[int, datetime] = {}
    for l in rows:
        add(l["created_at"], "sent", l, sender.get(l["id"], ""), "reissue" if l.get("replaces") else "ok")
        if l.get("delivered_at"):
            add(l["delivered_at"], "delivered", l, "system")
    for e in evs:
        lid = e["props"].get("link_id")
        l = by.get(lid) if isinstance(lid, int) else by.get(int(lid)) if str(lid).isdigit() else None
        if l is None or e["name"] == "guest.link_sent" or e["name"] == "link.reissued":
            continue
        if e["name"] == "link.reminded":
            add(e["ts"], "reminded", l, e["actor"])
        elif e["name"] == "link.revoked":
            revoked_at.setdefault(l["id"], e["ts"])
            add(e["ts"], "revoked", l, e["actor"], "reissued" if e["props"].get("reissued") else "ok")
    cur.execute("SELECT link_id, kind, result, client, ip_tag, ref, at FROM link_access WHERE link_id = ANY(%s) ORDER BY id", ([int(i) for i in ids],))
    for a in cur.fetchall():
        add(a["at"], "opened" if a["kind"] == "open" else "answered", by[a["link_id"]], "guest", a["result"], a["client"], a["ip_tag"], a["ref"])
    for l in rows:
        dead_at = revoked_at.get(l["id"])
        if l["expires_at"] <= now and (dead_at is None or dead_at > l["expires_at"]):
            add(l["expires_at"], "expired", l, "system")
    out.sort(key=lambda r: (r["_at"], r["link_id"]))
    for r in out:
        r.pop("_at")
    return out


def _cell(v) -> str:
    s = "" if v is None else str(v).replace("\r", " ").replace("\n", " ")
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t") else s


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(AUDIT_COLUMNS)
    for r in rows:
        w.writerow([_cell(r.get(c)) for c in AUDIT_COLUMNS])
    return buf.getvalue()


# ---- routes --------------------------------------------------------------------------------------------
def register(app: FastAPI, tenant, *, st, writer, reader, limit, job_of) -> None:
    install_log_filter()

    @app.middleware("http")
    async def guest_headers(request: Request, call_next):
        resp = await call_next(request)
        if request.url.path.startswith(GUEST_PREFIXES):
            for k, v in GUEST_HEADERS.items():
                resp.headers[k] = v
        return resp

    @app.post("/api/links/{lid}/reissue")
    async def reissue_link(lid: int, request: Request, role: str = Depends(writer)):
        limit(request)
        body = {}
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001  an empty body is fine
            body = {}
        s = st(request)
        if s.ports.mail is None:
            raise HTTPException(503, "mail delivery is not set up")
        with s.db.tx(role) as cur:
            cur.execute("SELECT * FROM guest_links WHERE id=%s FOR UPDATE", (lid,))
            old = cur.fetchone()
            if not old:  # RLS hides another pod's links: not yours reads the same as not found
                raise HTTPException(404, "link not found")
            hours = (body or {}).get("expiry_hours") if isinstance(body, dict) else None
            if hours is not None and hours not in WINDOWS:
                raise HTTPException(400, "expiry_hours must be 24, 48 or 72")
            cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (old["shortlist_id"],))
            job = job_of(cur, cur.fetchone()["job_id"])
            if s.pilot:
                s.pilot.require_recipients(request.state.grant, job, [old])
            try:
                new, key = reissue(cur, old, job, int(hours or window_of(old, int(tenant.guest.get("default_hours", 72)))),
                                   public_base(request), role, tenant=tenant, ports=s.ports)
            except ReissueError as e:
                raise HTTPException(e.status, e.msg) from None
        await flow.deliver_now(s.outbox, [key])
        with s.db.tx(role) as cur:
            rows = [r for r in flow.link_rows(cur, old["shortlist_id"]) if r["id"] == new["id"]]
            pub = flow.public_links(cur, rows)[0]
        return {**pub, "url": new["url"], "token": new["token"]}  # shown once, like a send

    @app.get("/api/shortlists/{sid}/link-audit.csv")
    def link_audit(sid: int, request: Request, role: str = Depends(reader)):
        with st(request).db.tx(role) as cur:
            cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (sid,))
            sl = cur.fetchone()
            if not sl:
                raise HTTPException(404, "shortlist not found")
            rows = audit_rows(cur, sid)
            emit(cur, "link.audit_exported", {"shortlist_id": sid, "job_id": sl["job_id"], "n": len(rows)}, actor=role)
        return Response(to_csv(rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="link-audit-{sid}.csv"', "Cache-Control": "no-store"})
