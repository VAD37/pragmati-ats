#!/usr/bin/env python3
"""Record real-model assess replies for every preloaded CV x job pair, so live resets cost $0 and still show real-AI results.

Run LOCALLY, never on the node:
    ATS_DEV_AI_CAP_USD=0.50 ANTHROPIC_API_KEY=... uv run python scripts/build_fixture_cache.py [carbon|silico|all] --confirm-spend

Prints the estimate first; without --confirm-spend it stops there. Every call goes through scripts/ai_ledger.py (cap + ledger).
Merges into fixtures/ai_cache/<tenant>.json: {"entries": {cache_key: reply}, "unassessed": {cache_key: reason}} where the key is the app's own assess_key
(masked text + criteria hash + prompt version + model). A mask, criteria, prompt or model change makes a key miss: rebuild.
Synthetic fixture CVs only; safe to commit.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT), str(ROOT / "scripts")]

import ai_ledger
from ats_core.config import Tenant, load_tenant
from ats_core.engine import Engine, criteria_of, guess_name, nonul
from ats_core.pipeline import assess, mask, parse_file
from ats_core.pipeline.assess import PROMPT_VERSION, UNASSESSED, assess_key
from ats_core.pipeline.extract import DictCache, PipelineCtx
from ats_core.reset import cache_path, cv_bytes, read_seed

OUT_TOKENS_EST = 1000


class LedgerAI:
    """Wraps an AI client: reserve before each call, commit after, release on failure."""

    def __init__(self, inner, model: str):
        self.inner, self.model = inner, model

    def assess(self, masked, crit, prompt_version):
        from ats_core.pipeline.assess import render_user

        r = ai_ledger.reserve(ai_ledger.estimate_usd(self.model, len(render_user(masked, crit)) + 1500, OUT_TOKENS_EST),
                              tool="build_fixture_cache", model=self.model, purpose="fixture cache assess")
        try:
            out = self.inner.assess(masked, crit, prompt_version)
        except BaseException:
            r.release()
            raise
        u = out.get("usage", {}) if isinstance(out, dict) else {}
        r.commit(u.get("tokens_in", 0), u.get("tokens_out", 0), u.get("cost_usd", 0.0))
        return out


def pairs(tenant: Tenant) -> list[tuple[str, str, bytes, dict]]:
    """(job id, file, bytes, criteria) for every preloaded file, the bench roll-off CVs the reset ingests for standard jobs, and the intake feed."""
    seed = read_seed(tenant)
    out = [(j["id"], f, cv_bytes(tenant, f), j["criteria"]) for j in seed.get("jobs", []) for f in j.get("preloaded", [])]
    try:
        from ats_core.ports import load_adapters

        ports = load_adapters(tenant.adapters, {"tenant": tenant, "get_app": lambda: None})
        if ports.bench is not None:
            for j in seed.get("jobs", []):
                if j.get("confidentiality", "standard") == "standard":
                    out += [(j["id"], b["file"], cv_bytes(tenant, b["file"]), j["criteria"]) for b in ports.bench.list_rolloffs()]
    except Exception as e:  # noqa: BLE001
        print(f"  note: bench roll-off CVs not included ({e})")
    return out + intake_pairs(tenant)


def intake_pairs(tenant: Tenant) -> list[tuple[str, str, bytes, dict]]:
    """The job-board feed (fixtures/intake/<tenant>.json): a pull on live replays these replies, so it costs $0.
    The name is the feed file name, exactly as the pull hands it to the engine (it feeds the masking, so the cache key)."""
    from ats_core.config import fixtures_dir

    p = fixtures_dir() / "intake" / f"{tenant.name}.json"
    if not p.exists():
        return []
    jobs = {j["id"]: j["criteria"] for j in read_seed(tenant).get("jobs", [])}
    out = []
    for it in json.loads(p.read_text(encoding="utf-8")).get("items", []):
        if it.get("job_id") not in jobs:
            continue
        try:
            out.append((it["job_id"], it["file"], cv_bytes(tenant, f"intake/{it['file']}"), jobs[it["job_id"]]))
        except FileNotFoundError:
            print(f"  note: intake file missing {it['file']}")
    return out


def masked_for(eng: Engine, name: str, data: bytes):
    doc = parse_file(name, data)
    for ln in doc.lines:
        ln.text = nonul(ln.text)
    return mask(doc, [guess_name(doc, name)], list(eng.tenant.employer_aliases))


def estimate(tenant: Tenant) -> tuple[int, float]:
    eng = Engine(tenant, None)
    ps = pairs(tenant)
    usd = 0.0
    for _, name, data, crit in ps:
        m = masked_for(eng, name, data)
        usd += ai_ledger.estimate_usd(tenant.model, sum(len(ln.text) for ln in m.lines) + 1500 + 200 * len(crit.get("skills", [])), OUT_TOKENS_EST)
    return len(ps), usd


def build(tenant: Tenant, ai, out_dir: Path | None = None) -> dict:
    """Run the real assess path for every pair and MERGE into the existing file: earlier entries are kept, a pair that came back as a good
    AI answer is overwritten, a failed call (quota, timeout, error) changes nothing. A pair the model read and could not assess
    (low confidence, refusal) is recorded under `unassessed`, so a live reset replays that outcome instead of reporting a stale cache."""
    eng = Engine(tenant, None)
    cache = DictCache()
    ctx = PipelineCtx(ai=LedgerAI(ai, tenant.model), ai_enabled=True, fault=None, cache=cache, model=tenant.model)
    p = (out_dir / f"{tenant.name}.json") if out_dir else cache_path(tenant)
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    entries, unassessed = dict(old.get("entries") or {}), dict(old.get("unassessed") or {})
    ok, bad, kept = 0, [], len(entries)
    for job_id, name, data, crit in pairs(tenant):
        masked = masked_for(eng, name, data)
        c = criteria_of(crit)
        key = assess_key(masked, c, tenant.model)
        ex = assess(masked, c, ctx)
        if ex.screened_by == "ai" and key in cache.d:
            ok += 1
            entries[key] = cache.d[key]
            unassessed.pop(key, None)
        elif ex.fallback_reason == "no_text":
            continue  # a scan has no text layer: nothing to read, no AI call, nothing to cache (the guardrail case)
        else:
            if ex.fallback_reason in UNASSESSED and key not in entries:
                unassessed[key] = ex.fallback_reason
            bad.append(f"{job_id}/{name}: {ex.fallback_reason}")
    assert len(entries) >= kept  # a run with failures never writes an emptier file
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"tenant": tenant.name, "model": tenant.model, "prompt_version": PROMPT_VERSION,
                             "note": "synthetic fixtures only; rebuild with scripts/build_fixture_cache.py (merges: failed calls keep old entries)",
                             "entries": dict(sorted(entries.items())), "unassessed": dict(sorted(unassessed.items()))},
                            indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {"tenant": tenant.name, "ok": ok, "failed": bad, "path": str(p), "entries": len(entries), "kept": kept}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tenant", nargs="?", default="all", choices=["carbon", "silico", "all"])
    ap.add_argument("--confirm-spend", action="store_true", help="actually call the model (the estimate is printed either way)")
    a = ap.parse_args(argv[1:])
    if not os.environ.get("ATS_DEV_AI_CAP_USD"):
        print("set ATS_DEV_AI_CAP_USD (the ledger cap for this run), e.g. ATS_DEV_AI_CAP_USD=0.50", file=sys.stderr)
        return 2
    names = ["carbon", "silico"] if a.tenant == "all" else [a.tenant]
    tenants = [load_tenant(n) for n in names]
    total = 0.0
    for t in tenants:
        n, usd = estimate(t)
        total += usd
        print(f"{t.name}: {n} CV x job pairs, model {t.model}, estimate ${usd:.4f}")
    print(f"total estimate ${total:.4f}, cap ${ai_ledger.cap_usd():.2f}, ledger {ai_ledger.path()}")
    if not a.confirm_spend:
        print("nothing sent. Add --confirm-spend to run.")
        return 2
    from ats_core.pipeline.extract import AnthropicAI

    rc = 0
    for t in tenants:
        rep = build(t, AnthropicAI(model=t.model))
        print(f"{t.name}: {rep['ok']} fresh, {rep['entries']} entries in all ({rep['kept']} before) -> {rep['path']}")
        for f in rep["failed"]:
            print(f"  NOT cached {f}")
            rc = 1
    print(ai_ledger.report().splitlines()[-1])
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
