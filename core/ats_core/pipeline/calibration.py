"""Label calibration: a strictly increasing map from the model's raw fit (0-100) to the displayed score.

Fitted by bench/fit2.py on silver DEV pairs only (168 CVs, 1669 pairs; no per-job fitting). Order never changes: no two fits tie or swap.
The raw fit stays in the evidence pane. Regenerate: uv run python bench/fit2.py --write-table"""

from __future__ import annotations

TABLE_VERSION = "silver-dev-quantile-v1"
TABLE: list[int] | None = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100]  # index = raw fit


def calibrated(fit: int) -> int:
    f = min(100, max(0, int(fit)))
    return TABLE[f] if TABLE else f
