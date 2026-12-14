"""Label calibration: a strictly increasing map from the model's raw fit (0-100) to the displayed score, fitted on silver DEV pairs only.

Order never changes: no two fits tie or swap. The raw fit stays in the evidence pane. Rebuild with `uv run python bench/fit2.py --write-table`."""

from __future__ import annotations

TABLE_VERSION = "none"
TABLE: list[int] | None = None  # 101 integers, index = raw fit


def calibrated(fit: int) -> int:
    f = min(100, max(0, int(fit)))
    return TABLE[f] if TABLE else f
