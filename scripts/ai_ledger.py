"""One append-only ledger for every non-app AI call (bench, scripts, evals), with a hard cap in code.

Library (stdlib only, so it also loads in the silver tools venv):
    from ai_ledger import reserve, estimate_usd
    r = reserve(est_usd, tool="bench:e2", model="claude-haiku-5-5", purpose="score cv x jd")  # raises CapExceeded
    resp = client.messages.create(...)
    r.commit(tokens_in, tokens_out, usd)     # or r.release() when the call failed

CLI: uv run python scripts/ai_ledger.py [--backfill]   (totals by day/tool/model, remaining dev budget)

Env: ATS_DEV_AI_CAP_USD (default 5.00), ATS_DEV_AI_START (default 2026-12-14), ATS_AI_LEDGER (path override).
Entries with "historical": true are listed but never count against the cap (silver labelling, paid before the ledger).
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

try:  # POSIX
    import fcntl
except ImportError:  # Windows: msvcrt byte-range lock on the ledger file (same check + append guarantee)
    fcntl = None
    import msvcrt


def _flock(f, on: bool) -> None:
    if fcntl is not None:
        fcntl.flock(f, fcntl.LOCK_EX if on else fcntl.LOCK_UN)
        return
    f.seek(0)
    msvcrt.locking(f.fileno(), msvcrt.LK_LOCK if on else msvcrt.LK_UNLCK, 1)  # LK_LOCK retries for about 10 s, then raises


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / ".agents/local/ai-ledger.jsonl"
DEFAULT_CAP = 5.00
DEFAULT_START = "2026-12-14"
CONFIRM_OVER_USD = 1.00
# One price table for the app and the ledger: core/ats_core/prices.py (stdlib only, loaded by path so the silver venv works too).
import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("ats_prices", ROOT / "core/ats_core/prices.py")
_prices = _ilu.module_from_spec(_spec)
sys.modules["ats_prices"] = _prices  # dataclass-free module, but keeps reload cheap
_spec.loader.exec_module(_prices)
PRICES = _prices.PRICES
_lock = threading.Lock()


class CapExceeded(BaseException):
    pass


class NeedsConfirm(RuntimeError):
    pass


def path() -> Path:
    return Path(os.environ.get("ATS_AI_LEDGER") or DEFAULT_PATH)


def cap_usd() -> float:
    v = os.environ.get("ATS_DEV_AI_CAP_USD")
    return float(v) if v not in (None, "") else DEFAULT_CAP


def start_ts() -> float:
    d = os.environ.get("ATS_DEV_AI_START") or DEFAULT_START
    return datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp()


def estimate_usd(model: str, chars_in: int, max_out_tokens: int) -> float:
    """Upper-ish estimate before a call: chars/3 input tokens, the full output allowance."""
    pin, pout, _ = _prices.price(model)  # unknown model: UnknownModel, no call, no guess
    return round((chars_in / 3 * pin + max_out_tokens * pout) / 1e6, 6)


def _read(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            try:
                out.append(json.loads(ln))
            except ValueError:
                continue
    return out


STALE_S = 15 * 60  # an open reservation older than this is a crashed run: it stops counting (and --reconcile closes it)


def settle(rows: list[dict], now: float | None = None) -> list[dict]:
    """Collapse reserve/commit/release lines into one row per call: committed usd wins, a released reserve is 0,
    an open reserve counts at its estimate for 15 minutes, then it is stale: 0 and flagged."""
    now = time.time() if now is None else now
    by: dict[str, dict] = {}
    out: list[dict] = []
    for r in rows:
        k = r.get("kind", "call")
        if k == "reserve":
            by[r["id"]] = {**r, "usd": r["est_usd"], "tin": 0, "tout": 0}
            out.append(by[r["id"]])
        elif k in ("commit", "release") and r.get("id") in by:
            row = by[r["id"]]
            if k == "release":
                if not row.get("committed"):  # a release never undoes a paid call
                    row["usd"] = 0.0
            else:
                row.update(usd=r["usd"], tin=r.get("tin", 0), tout=r.get("tout", 0), committed=True)
        else:
            out.append({**r, "tin": r.get("tin", 0), "tout": r.get("tout", 0)})
    for row in out:
        if row.get("kind") == "reserve" and not row.get("committed") and row["usd"] and now - row.get("ts", now) > STALE_S:
            row["stale"], row["usd"] = True, 0.0
    return out


def reconcile(close: bool = True) -> list[dict]:
    """Stale open reservations (never committed or released). Closes them with a release line so they are listed once."""
    stale = [r for r in settle(_read(path())) if r.get("stale")]
    if close:
        for r in stale:
            _append({"kind": "release", "id": r["id"], "ts": int(time.time()), "stale": True})
    return stale


def total_usd(rows: list[dict] | None = None, since: float | None = None) -> float:
    rows = settle(_read(path()) if rows is None else rows)
    s = start_ts() if since is None else since
    return round(sum(r["usd"] for r in rows if not r.get("historical") and r.get("ts", 0) >= s), 6)


def _append(row: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


class Reservation:
    def __init__(self, id_: str, est: float, tool: str, model: str):
        self.id, self.est, self.tool, self.model = id_, est, tool, model

    def commit(self, tin: int, tout: int, usd: float) -> None:
        _append({"kind": "commit", "id": self.id, "ts": int(time.time()), "tin": int(tin), "tout": int(tout), "usd": round(float(usd), 6)})

    def release(self) -> None:
        _append({"kind": "release", "id": self.id, "ts": int(time.time())})


def reserve(est_usd: float, tool: str = "unknown", model: str = "", purpose: str = "") -> Reservation:
    """Call BEFORE every request. Raises CapExceeded when this call would take the total past the cap."""
    p = path()
    with _lock:
        p.parent.mkdir(parents=True, exist_ok=True)
        lp = p if fcntl is not None else p.with_name(p.name + ".lock")  # Windows locks are mandatory: lock a side file, not the ledger
        with open(lp, "a+", encoding="utf-8") as lockf:  # cross-process: hold the file lock over check + append
            _flock(lockf, True)
            try:
                spent, cap = total_usd(), cap_usd()
                if spent + est_usd > cap:
                    raise CapExceeded(
                        f"AI dev spend cap reached: ${spent:.2f} spent since {os.environ.get('ATS_DEV_AI_START') or DEFAULT_START}, "
                        f"this call ~${est_usd:.4f}, cap ${cap:.2f} (ATS_DEV_AI_CAP_USD). Nothing was sent. "
                        f"Raise the cap on purpose or use cached/dry-run paths.")
                rid = uuid.uuid4().hex[:12]
                _append({"kind": "reserve", "id": rid, "ts": int(time.time()), "tool": tool, "model": model,
                         "est_usd": round(est_usd, 6), "purpose": purpose})
            finally:
                _flock(lockf, False)
    return Reservation(rid, est_usd, tool, model)


def require_confirm(est_usd: float, confirmed: bool) -> None:
    """A run estimated over $1 needs --confirm-spend."""
    if est_usd > CONFIRM_OVER_USD and not confirmed:
        raise NeedsConfirm(f"estimated ${est_usd:.2f} is over ${CONFIRM_OVER_USD:.2f}: rerun with --confirm-spend (or --dry-run to look only)")


def backfill(silver_dir: Path | None = None) -> int:
    """Once: bench spend.jsonl as per-run rows, silver labelling cost.jsonl as ONE historical line. Idempotent."""
    d = silver_dir or ROOT / ".agents/local/silver"
    have = {r.get("backfill") for r in _read(path())}
    n = 0
    sp = d / "spend.jsonl"
    if sp.exists() and "spend.jsonl" not in have:
        for ln in sp.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                _append({"kind": "call", "ts": r["ts"], "tool": f"bench:{r['engine']}", "model": r["model"], "tin": 0, "tout": 0,
                         "usd": r["usd"], "purpose": f"backfill: {r['calls']} calls", "backfill": "spend.jsonl"})
                n += 1
    cj = d / "cost.jsonl"
    if cj.exists() and "cost.jsonl" not in have:
        rows = [json.loads(x) for x in cj.read_text().splitlines() if x.strip()]
        _append({"kind": "call", "ts": int(cj.stat().st_mtime), "tool": "silver-label", "model": "claude-fable-5-2",
                 "tin": sum(r["input_tokens"] + r.get("cache_read_input_tokens", 0) + r.get("cache_creation_input_tokens", 0) for r in rows),
                 "tout": sum(r["output_tokens"] for r in rows), "usd": round(sum(r["usd"] for r in rows), 2), "historical": True,
                 "purpose": f"silver labelling, {len(rows)} CVs, separate historical line (not in the cap)", "backfill": "cost.jsonl"})
        n += 1
    return n


def report() -> str:
    rows = settle(_read(path()))
    cap = cap_usd()
    L = [f"ledger {path()}", f"cap ${cap:.2f} since {os.environ.get('ATS_DEV_AI_START') or DEFAULT_START} (ATS_DEV_AI_CAP_USD, ATS_DEV_AI_START)"]
    for title, key in (("by day", lambda r: datetime.fromtimestamp(r["ts"], UTC).strftime("%Y-%m-%d")),
                       ("by tool", lambda r: r.get("tool", "?")), ("by model", lambda r: r.get("model") or "?")):
        agg: dict[str, list] = defaultdict(lambda: [0, 0.0, 0, 0])
        for r in rows:
            a = agg[key(r) + (" (historical)" if r.get("historical") else "")]
            a[0] += 1
            a[1] += r["usd"]
            a[2] += r["tin"]
            a[3] += r["tout"]
        L.append(f"-- {title}")
        L += [f"  {k:34s} {v[0]:5d} calls  ${v[1]:8.2f}  in {v[2]:>9,}  out {v[3]:>8,}" for k, v in sorted(agg.items())]
    counted = total_usd(rows)
    hist = round(sum(r["usd"] for r in rows if r.get("historical")), 2)
    L += [f"counted since start: ${counted:.2f}", f"historical (not counted): ${hist:.2f}", f"remaining dev budget: ${max(cap - counted, 0):.2f}"]
    return "\n".join(L)


if __name__ == "__main__":
    if "--reconcile" in sys.argv:
        st = reconcile()
        for r in st:
            age = int((time.time() - r["ts"]) / 60)
            print(f"stale reservation {r['id']} {r.get('tool', '?')} {r.get('model', '?')} est ${r['est_usd']:.4f}, open {age} min: closed, not counted")
        print(f"{len(st)} stale reservation(s) closed")
    if "--backfill" in sys.argv:
        print(f"backfilled {backfill()} rows")
    print(report())
