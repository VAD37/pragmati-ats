"""Check that a deployment holds every seeded CV after a demo reset.

Usage: seed_check.py <base_url> <tenant>   e.g. seed_check.py https://ats-carbon.vad37.com carbon
Exit 1 when any job shows fewer CVs than its seed `preloaded` list (a CV failed at ingest).
"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    base, tenant = argv[1].rstrip("/"), argv[2]
    seed = json.loads((ROOT / "fixtures" / "seed" / f"{tenant}.json").read_text())
    want = {j["id"]: len(j.get("preloaded", [])) for j in seed["jobs"]}
    req = urllib.request.Request(f"{base}/api/jobs", headers={"Cookie": "ats_role=fde", "User-Agent": "ats-seed-check/1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        got = {j["id"]: j["cv_count"] for j in json.load(r)}
    bad = 0
    for job, n in sorted(want.items()):
        have = got.get(job)
        ok = have is not None and have >= n
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {job}: {have} CVs, seed preloads {n}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
