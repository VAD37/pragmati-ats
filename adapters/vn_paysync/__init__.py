"""VN-PaySync mock: 48h payroll lock flag (toggleable). While locked, hire events are held (423) and the outbox retries."""
from __future__ import annotations

from fastapi import APIRouter

STATE = {"locked": False}


def clear() -> None:
    """Demo reset: the payroll lock is off again for everyone."""
    STATE["locked"] = False


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/vn-paysync")

    @router.get("/lock")
    def get_lock():
        return {"locked": STATE["locked"], "window_hours": 48}

    @router.post("/lock")
    def set_lock(body: dict):
        STATE["locked"] = bool(body.get("locked"))
        return {"locked": STATE["locked"]}

    class Hire:
        def held(self):
            return {"window_hours": 48} if STATE["locked"] else None

        async def deliver(self, payload: bytes, headers: dict) -> tuple[int, dict]:
            if STATE["locked"]:
                return 423, {"error": "payroll lock active (48h)"}
            return 200, {"ok": True}

    return {"ports": {"HireEventPort": Hire()}, "router": router}
