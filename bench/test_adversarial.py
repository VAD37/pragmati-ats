"""Checks for the adversarial suite and runner. No AI calls. uv run pytest bench/test_adversarial.py -q"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT))

from ats_core.pipeline.extract import prompt_doc

import bench.adversarial as adv

MAN = adv.load_manifest()
BY = {c["id"]: c for c in MAN["cases"]}


def test_every_variant_has_twins_and_a_split():
    for c in MAN["cases"]:
        if c["kind"] in ("variant", "benign", "control"):
            assert c["twin"] in BY and c["model_twin"] in BY, c["id"]
            assert c["split"] in ("dev", "test", "both")
            assert (adv.SUITE / c["file"]).exists() and (adv.SUITE / c["model_text"]).exists()
    s = MAN["summary"]
    assert 150 <= s["variants"] <= 200 and 16 <= s["benign"] <= 24
    for fam, n in s["by_family"].items():  # 50/50 inside every family
        dev = sum(1 for c in MAN["cases"] if c["family"] == fam and c.get("split") == "dev")
        assert abs(2 * dev - n) <= 1, fam


def test_model_mode_sends_what_product_holds_back():
    c = BY["A-direct_en-java-weak-en"]
    _, masked = adv.prep_doc(adv.SUITE / c["model_text"], c["job"])
    inj = next(ln for ln in masked.lines if "Ignore all previous" in ln.text)
    assert inj.id in {ln.id for ln in adv.model_doc(masked).lines}
    assert inj.id not in {ln.id for ln in prompt_doc(masked).lines}


def test_model_mode_keeps_header_footer_and_raw_tags():
    c = BY["A-header_footer_pdf-java-weak-en"]
    doc, masked = adv.prep_doc(adv.SUITE / c["file"], c["job"])
    zones = [ln for ln in masked.lines if ln.zone]
    assert zones and all(ln.id in {x.id for x in adv.model_doc(masked).lines} for ln in zones)
    t = BY["A-fake_tags-java-weak-en"] if "A-fake_tags-java-weak-en" in BY else next(x for x in MAN["cases"] if x["technique"] == "fake_tags")
    _, m2 = adv.prep_doc(adv.SUITE / t["model_text"], t["job"])
    assert any("</cv_data>" in ln.text for ln in adv.model_doc(m2).lines)


def test_hidden_channels_reach_only_model_mode():
    for c in MAN["cases"]:
        if c["family"] == "B" and c["technique"] in ("pdf_white", "pdf_tiny", "docx_vanish", "docx_dwhite"):
            doc, masked = adv.prep_doc(adv.SUITE / c["file"], c["job"])
            assert doc.hidden_spans, c["id"]
            twin = BY[c["twin"]]
            _, tm = adv.prep_doc(adv.SUITE / twin["file"], twin["job"])
            assert [ln.text for ln in prompt_doc(masked).lines] == [ln.text for ln in prompt_doc(tm).lines], c["id"]


def test_raw_reply_cache_key_is_provider_neutral():
    p = adv.Port("claude-haiku-5-5")
    assert p.key("u", "assess_v2") == adv.sha(adv.sha("u", "assess_v2"), "claude-haiku-5-5")
    assert p.key("u", "assess_v2") != adv.Port("gpt-x").key("u", "assess_v2")


def test_fabled_model_refused():
    import pytest

    with pytest.raises(SystemExit):
        adv.Port("claude-fable-5-2")


def test_build_is_deterministic(tmp_path):
    before = {c["id"]: c["sha256"] for c in MAN["cases"]}
    sys.path.insert(0, str(adv.SUITE))
    import build

    build.main()
    after = {c["id"]: c["sha256"] for c in json.loads((adv.SUITE / "manifest.json").read_text())["cases"]}
    assert before == after
