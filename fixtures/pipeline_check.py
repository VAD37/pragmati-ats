"""Run fixtures through ats_core.pipeline (MockAI) and compare with fixtures/expected. Run: uv run python fixtures/pipeline_check.py"""
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "core"))
from ats_core.pipeline import Criteria, DictCache, MockAI, PipelineCtx, assess, mask, parse_file, score  # noqa: E402

BAND_ORDER = "DCBA"


def main(verbose=True) -> int:
    bad = 0
    for tenant in ("carbon", "silico"):
        seed = json.loads((ROOT / "seed" / f"{tenant}.json").read_text())
        exp = json.loads((ROOT / "expected" / f"{tenant}.json").read_text())["entries"]
        jobs = {j["id"]: Criteria(**j["criteria"]) for j in seed["jobs"]}
        for e in exp:
            p = ROOT / "cvs" / tenant / e["file"]
            doc = parse_file(p.name, p.read_bytes())
            m = mask(doc)
            ctx = PipelineCtx(ai=MockAI(), ai_enabled=True, fault=None, cache=DictCache(), model="claude-haiku-5-5")
            ex = assess(m, jobs[e["job_id"]], ctx)
            s = score(ex, jobs[e["job_id"]], doc.lines)
            lo, hi = e["band_range"]
            i = sorted(BAND_ORDER.index(x) for x in (lo, hi)); ok = i[0] <= BAND_ORDER.index(s.band) <= i[1]
            ok = ok and e["score_range"][0] - 3 <= s.score <= e["score_range"][1] + 3 or (s.band == "D" and e["band_range"] == ["D", "D"])
            if verbose or not ok:
                print(("ok  " if ok else "BAD ") + f"{tenant} {e['job_id']} {e['file'][:44]:44} {s.score:3} {s.band} {s.bucket:16} "
                      f"exp {e['band_range']} {e['bucket']}  {s.reason[:70]}")
            bad += not ok
    return bad


if __name__ == "__main__":
    n = main()
    sys.exit(1 if n else 0)
