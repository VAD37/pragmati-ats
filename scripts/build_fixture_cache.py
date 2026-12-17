#!/usr/bin/env python3
"""Record real-model assess replies for every preloaded CV x job pair, so live resets cost $0 and still show real-AI results.

Run LOCALLY, never on the node:
    ATS_DEV_AI_CAP_USD=0.50 ANTHROPIC_API_KEY=... uv run python scripts/build_fixture_cache.py [carbon|silico|all] [--second-pass] --confirm-spend

--showcase-pool selects only the 120 synthetic Silico PDFs and their assigned jobs.

--new-job records the "Use sample" path of the new-job flow: the draft for fixtures/sample_jd/<tenant>.json (one small call, keyed by
the masked job text + job_draft_v1 + model) and the first-pass scores of every pool CV against the criteria that draft gives, so on live
"Use sample" -> Confirm -> "Rank the pool" replays at $0. If the person edits the criteria, the pool is scored fresh (inside AI_BUDGET_USD).

--second-pass records the tenant's second check instead (`second_pass` block: Sonnet 5.5, effort low, assess_v2) for the same pairs,
so a second check on live replays them at $0. Its keys carry that model and prompt, so both kinds live in one file.
Only misses are sent: a pair whose key (or recorded unassessed outcome) is already in the file costs nothing and is not re-called.
Prints the miss count and its estimate first; without --confirm-spend it stops there. Every call goes through scripts/ai_ledger.py (cap + ledger).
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
OUT_TOKENS_EST_SECOND = 1500  # the second check thinks a little at effort low before its JSON reply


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

    def draft_criteria(self, cleaned: str):
        r = ai_ledger.reserve(ai_ledger.estimate_usd(self.model, len(cleaned) + 1200, 600), tool="build_fixture_cache", model=self.model,
                              purpose="fixture cache job draft")
        try:
            out = self.inner.draft_criteria(cleaned)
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
                    out += [(j["id"], b["file"], cv_bytes(tenant, b["file"]), j["criteria"]) for b in ports.bench.list_rolloffs()
                            if not b.get("jobs") or j["id"] in b["jobs"]]  # same rule as reset: a roll-off may name its demands
    except Exception as e:  # noqa: BLE001
        print(f"  note: bench roll-off CVs not included ({e})")
    return out + intake_pairs(tenant)


def showcase_pairs(tenant: Tenant) -> list[tuple[str, str, bytes, dict]]:
    from ats_core.config import fixtures_dir

    root = fixtures_dir() / tenant["showcase_pool"]
    jobs = {j["id"]: j["criteria"] for j in read_seed(tenant)["jobs"]}
    out = []
    for person in json.loads((root / "manifest.json").read_text(encoding="utf-8"))["candidates"]:
        path = (root / person["file"]).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix.lower() != ".pdf":
            raise ValueError("Unexpected showcase document")
        job = person["job_id"]
        out.append((job, path.name, path.read_bytes(), jobs[job]))
    return out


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


def sample_draft(tenant: Tenant, out_dir: Path | None = None) -> tuple[str, str, dict | None]:
    """(cleaned sample text, draft cache key, recorded draft or None). Cleaned exactly as POST /api/jobs/draft cleans it."""
    from ats_core.config import fixtures_dir
    from ats_core.pipeline import jobdraft

    d = json.loads((fixtures_dir() / "sample_jd" / f"{tenant.name}.json").read_text(encoding="utf-8"))
    names = [p["client_name"] for p in read_seed(tenant).get("pods", [])] + list(tenant.employer_aliases)
    cleaned, _ = jobdraft.clean(d["text"], names)
    key = jobdraft.draft_key(cleaned, tenant.model)
    p = (out_dir / f"{tenant.name}.json") if out_dir else cache_path(tenant)
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    hit = (old.get("entries") or {}).get(key)
    return cleaned, key, (hit or {}).get("draft")


def new_job_criteria(cleaned: str, raw: dict | None) -> dict:
    """The criteria the app stores when the person confirms the sample draft unchanged (engine.draft_job, then POST /api/jobs)."""
    from ats_core.pipeline import jobdraft

    c = jobdraft.normalize(raw) if raw is not None else None
    if c is None or not jobdraft.enough(c):
        c = jobdraft.normalize(jobdraft.keywords_draft(cleaned))
    return jobdraft.normalize({**c, "title": c["title"]})


def record_draft(tenant: Tenant, ai, out_dir: Path | None = None) -> dict:
    """Record the sample draft (if missing) into the fixture file; returns the draft."""
    cleaned, key, raw = sample_draft(tenant, out_dir)
    if raw is not None:
        return raw
    got = LedgerAI(ai, tenant.model).draft_criteria(cleaned)
    usage = got.pop("usage", {}) or {}
    p = (out_dir / f"{tenant.name}.json") if out_dir else cache_path(tenant)
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"tenant": tenant.name, "entries": {}, "unassessed": {}}
    old.setdefault("entries", {})[key] = {"draft": got, "model": tenant.model, "cost_usd": usage.get("cost_usd", 0)}
    old["entries"] = dict(sorted(old["entries"].items()))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(old, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return got


def masked_for(eng: Engine, name: str, data: bytes):
    doc = parse_file(name, data)
    for ln in doc.lines:
        ln.text = nonul(ln.text)
    return mask(doc, [guess_name(doc, name)], list(eng.tenant.employer_aliases))


def mode_of(tenant: Tenant, second: bool) -> tuple[str, str]:
    """(model, prompt version) the recording uses: the first pass (ai block) or the second check (second_pass block)."""
    if second:
        return tenant.second_pass["model"], tenant.second_pass["prompt"]
    return tenant.model, tenant.prompt


def recorded(tenant: Tenant, out_dir: Path | None = None) -> set[str]:
    """Keys already in the fixture file (good replies and recorded unassessed outcomes): never re-called."""
    p = (out_dir / f"{tenant.name}.json") if out_dir else cache_path(tenant)
    if not p.exists():
        return set()
    old = json.loads(p.read_text(encoding="utf-8"))
    return set(old.get("entries") or {}) | set(old.get("unassessed") or {})


def misses(tenant: Tenant, second: bool = False, out_dir: Path | None = None, new_job: dict | None = None,
           *, showcase: bool = False) -> tuple[int, list[tuple]]:
    """(pairs in all, [(job, name, data, crit, masked, key)] for the pairs whose key is not in the file yet).
    new_job: criteria of the sample new job; every pool CV is paired with it instead of its own job."""
    eng = Engine(tenant, None)
    model, prompt = mode_of(tenant, second)
    have = recorded(tenant, out_dir)
    ps = showcase_pairs(tenant) if showcase else pairs(tenant)
    if new_job is not None:
        ps = list({name: ("new-job", name, data, new_job) for _j, name, data, _c in ps}.values())
    out = []
    for job_id, name, data, crit in ps:
        m = masked_for(eng, name, data)
        if m.needs_ocr or not any(ln.text.strip() for ln in m.lines):
            continue  # a scan has no text layer: nothing to send
        key = assess_key(m, criteria_of(crit), model, prompt)
        if key not in have:
            out.append((job_id, name, data, crit, m, key))
    return len(ps), out


def estimate(tenant: Tenant, second: bool = False, out_dir: Path | None = None, new_job: dict | None = None,
           *, showcase: bool = False) -> tuple[int, int, float]:
    """(pairs in all, misses, dollars for the misses only)."""
    model, _ = mode_of(tenant, second)
    n, todo = misses(tenant, second, out_dir, new_job, showcase=showcase)
    out_tokens = OUT_TOKENS_EST_SECOND if second else OUT_TOKENS_EST
    usd = sum(ai_ledger.estimate_usd(model, sum(len(ln.text) for ln in m.lines) + 1500 + 200 * len(crit.get("skills", [])), out_tokens)
              for _, _, _, crit, m, _ in todo)
    return n, len(todo), usd


def build(tenant: Tenant, ai, out_dir: Path | None = None, second: bool = False, new_job: dict | None = None,
           *, showcase: bool = False) -> dict:
    """Run the real assess path for every pair and MERGE into the existing file: earlier entries are kept, a pair that came back as a good
    AI answer is overwritten, a failed call (quota, timeout, error) changes nothing. A pair the model read and could not assess
    (low confidence, refusal) is recorded under `unassessed`, so a live reset replays that outcome instead of reporting a stale cache."""
    model, prompt = mode_of(tenant, second)
    cache = DictCache()
    ctx = PipelineCtx(ai=LedgerAI(ai, model), ai_enabled=True, fault=None, cache=cache, model=model, prompt=prompt)
    p = (out_dir / f"{tenant.name}.json") if out_dir else cache_path(tenant)
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    entries, unassessed = dict(old.get("entries") or {}), dict(old.get("unassessed") or {})
    ok, bad, kept = 0, [], len(entries)
    _, todo = misses(tenant, second, out_dir, new_job, showcase=showcase)  # a pair already in the file is never re-called
    for job_id, name, _data, crit, masked, key in todo:
        c = criteria_of(crit)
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
    head = {"model": old.get("model", tenant.model), "prompt_version": old.get("prompt_version", PROMPT_VERSION)} if second else \
        {"model": tenant.model, "prompt_version": PROMPT_VERSION}
    sp = {"second_pass": {"model": model, "prompt_version": prompt}} if second else ({"second_pass": old["second_pass"]} if old.get("second_pass") else {})
    p.write_text(json.dumps({"tenant": tenant.name, **head, **sp,
                             "note": "synthetic fixtures only; rebuild with scripts/build_fixture_cache.py (merges: failed calls keep old entries)",
                             "entries": dict(sorted(entries.items())), "unassessed": dict(sorted(unassessed.items()))},
                            indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {"tenant": tenant.name, "ok": ok, "failed": bad, "path": str(p), "entries": len(entries), "kept": kept, "sent": len(todo)}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tenant", nargs="?", default="all", choices=["carbon", "silico", "all"])
    ap.add_argument("--confirm-spend", action="store_true", help="actually call the model (the estimate is printed either way)")
    ap.add_argument("--second-pass", action="store_true", help="record the tenant's second check (second_pass block) instead of the first pass")
    ap.add_argument("--new-job", action="store_true", help="record the sample-JD draft and the pool scored against its criteria (first pass)")
    ap.add_argument("--showcase-pool", action="store_true", help="only Silico showcase PDFs against their assigned jobs")
    a = ap.parse_args(argv[1:])
    if a.showcase_pool and (a.tenant != "silico" or a.new_job or a.second_pass):
        ap.error("--showcase-pool requires silico and selects the assigned first pass only")
    if a.new_job and a.second_pass:
        print("--new-job records the first pass only", file=sys.stderr)
        return 2
    if not os.environ.get("ATS_DEV_AI_CAP_USD"):
        print("set ATS_DEV_AI_CAP_USD (the ledger cap for this run), e.g. ATS_DEV_AI_CAP_USD=0.50", file=sys.stderr)
        return 2
    names = ["carbon", "silico"] if a.tenant == "all" else [a.tenant]
    tenants = [load_tenant(n) for n in names]
    total = 0.0
    crits: dict[str, dict | None] = {}
    for t in tenants:
        if a.new_job:
            cleaned, _key, raw = sample_draft(t)
            if raw is None:
                print(f"{t.name}: sample draft not recorded yet: 1 call (~${ai_ledger.estimate_usd(t.model, len(cleaned) + 1200, 600):.4f}); "
                      "the pool estimate below uses the keyword draft, the real one follows the recorded draft")
            crits[t.name] = new_job_criteria(cleaned, raw)
        n, miss, usd = estimate(t, a.second_pass, new_job=crits.get(t.name), showcase=a.showcase_pool)
        total += usd
        model, prompt = mode_of(t, a.second_pass)
        print(f"{t.name}: {n} CV x job pairs, {miss} not in the file yet (only these are sent), model {model} {prompt}, estimate ${usd:.4f}")
    print(f"total estimate ${total:.4f} (misses only), cap ${ai_ledger.cap_usd():.2f}, ledger {ai_ledger.path()}")
    if not a.confirm_spend:
        print("nothing sent. Add --confirm-spend to run.")
        return 2
    from ats_core.pipeline.extract import AnthropicAI

    rc = 0
    for t in tenants:
        if a.second_pass:
            sp = t.second_pass
            ai = AnthropicAI(model=sp["model"], effort=sp["effort"], max_tokens=sp["max_tokens"], timeout=90.0)
        else:
            ai = AnthropicAI(model=t.model)
        nj = None
        if a.new_job:
            cleaned, _key, _raw = sample_draft(t)
            nj = new_job_criteria(cleaned, record_draft(t, ai))
        rep = build(t, ai, second=a.second_pass, new_job=nj, showcase=a.showcase_pool)
        print(f"{t.name}: {rep['sent']} sent, {rep['ok']} fresh, {rep['entries']} entries in all ({rep['kept']} before) -> {rep['path']}")
        for f in rep["failed"]:
            print(f"  NOT cached {f}")
            rc = 1
    print(ai_ledger.report().splitlines()[-1])
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
