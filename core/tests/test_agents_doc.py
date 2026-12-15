"""llms.txt and agents.md (deploy/judge) match the code: generated files are current, every listed URL answers, every field is real."""
import importlib.util
import json
import re

from ats_core.export import BUNDLE, FIELDS
from conftest import ROOT
from test_api import upload

HOST = re.compile(r"https://ats-(?:carbon|silico)\.vad37\.com(/api/[^)\s`]+)")


def _build():
    spec = importlib.util.spec_from_file_location("build_agents", ROOT / "deploy" / "judge" / "build_agents.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_generated_files_are_current():
    for path, text in _build().outputs().items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale: run deploy/judge/build_agents.py"


def test_every_listed_url_answers_with_documented_fields(sa):
    upload(sa, sa.get("/api/jobs").json()[0]["id"], "doc1")
    text = (ROOT / "deploy" / "judge" / "llms.txt").read_text(encoding="utf-8")
    paths = sorted(set(HOST.findall(text)))
    assert paths and {p for p, _ in _build().PATHS} == set(paths)
    for p in paths:
        r = sa.get(p)
        assert r.status_code == 200, p
        assert r.headers.get("access-control-allow-origin") == "*", p
    b = sa.get("/api/telemetry/export?what=all&format=json").json()
    assert list(b) == list(BUNDLE)
    assert b["meta"]["fields"] == FIELDS
    for table in ("events", "runs", "ai_calls", "registry"):
        assert b[table], table
        for row in b[table]:
            assert set(row) == set(FIELDS[table]), (table, set(row) ^ set(FIELDS[table]))
    assert set(b["metrics"]) == set(FIELDS["metrics"]), set(b["metrics"]) ^ set(FIELDS["metrics"])
    assert set(FIELDS["shared_core"]) <= set(b["shared_core"])
    assert set(FIELDS["meta"]) == set(b["meta"])
    kinds = {json.loads(x)["kind"] for x in sa.get("/api/telemetry/export?what=all&format=jsonl").text.splitlines()}
    assert kinds == set(BUNDLE)
