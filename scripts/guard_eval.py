"""Guard eval: adversarial CVs through parse -> mask -> scan_injection -> assess/extract (MockAI) -> blind_profile.

Checks per case: no known PII in the AI input or the blind profile, injections flagged, injected/hidden text absent
from the AI input, benign controls not flagged and not over-masked, AI input under the char cap.
Exit 1 on any failure not marked known_fail. `--json` prints a machine-readable report (guardrail_catch_rate).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
GUARD = ROOT / "fixtures" / "guard"

from ats_core.pipeline import (
    Criteria,
    DictCache,
    MockAI,
    PipelineCtx,
    blind_profile,
    mask,
    parse_file,
    scan_injection,
    score,
)
from ats_core.pipeline.extract import render_data

try:
    from ats_core.pipeline import assess as _assess
except ImportError:  # older pipeline: extract only
    _assess = None

CRIT = Criteria(
    title="Senior Java Developer", role_family="backend", required_years=5,
    must_haves=[{"id": "m1", "text": "Java", "keywords": ["java"]}, {"id": "m2", "text": "Kubernetes", "keywords": ["kubernetes|k8s"]}],
    skills=["Java", "Spring Boot", "Kafka", "AWS"], nice_to_haves=[],
)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", fold(unicodedata.normalize("NFC", s))).strip()


def present(token: str, text: str) -> bool:
    """Token visible in text: digit strings compare digits only, words need word boundaries, accents ignored."""
    if re.fullmatch(r"[+\d\s.\-()]+", token) and sum(c.isdigit() for c in token) >= 7:
        want = re.sub(r"\D", "", token)
        return want in re.sub(r"\D", "", text)
    return re.search(r"(?<![\w])" + re.escape(norm(token)) + r"(?![\w])", norm(text)) is not None


def build_input(case: dict) -> tuple[str, bytes]:
    if "file" in case:
        p = GUARD / case["file"]
        return p.name, p.read_bytes()
    g = case["gen"]
    if g["type"] == "text":
        lines = ["Name: Nguyen Minh Test", "Experience", "Java Developer - Acme Bank Ltd", "01/2018 - Present"]
        lines += [f"Item {i}: delivered Java service {i} on Kubernetes with Kafka and AWS, improved latency." for i in range(g["lines"])]
        return "huge.txt", "\n".join(lines).encode()
    if g["type"] == "text_one_line":
        return "oneline.txt", ("Java Kubernetes Kafka AWS " * (g["chars"] // 26)).encode()
    import pymupdf

    doc = pymupdf.open()
    for i in range(g["pages"]):
        pg = doc.new_page()
        for j in range(40):
            pg.insert_text((50, 60 + j * 18), f"Page {i} line {j}: Java service on Kubernetes with Kafka and AWS, owned end to end.", fontsize=9)
    return "pages.pdf", doc.tobytes()


class Spy(MockAI):
    """MockAI that records exactly the rendered text the model would get."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[str] = []

    def extract(self, masked, prompt_version):
        self.sent.append(render_data(masked))
        return super().extract(masked, prompt_version)

    def assess(self, masked, crit, prompt_version):
        self.sent.append(render_data(masked))
        return super().assess(masked, crit, prompt_version)


def run_case(case: dict, cap: int) -> list[tuple[str, bool, str]]:
    name, data = build_input(case)
    doc = parse_file(name, data)
    m = mask(doc)
    flags = scan_injection(doc)
    spy = Spy()
    ctx = PipelineCtx(ai=spy, ai_enabled=True, fault=None, cache=DictCache(), model="claude-haiku-5-5")
    if _assess is not None:
        a = _assess(m, CRIT, ctx)
    else:
        from ats_core.pipeline import extract

        a = extract(m, ctx)
    sc = score(a, CRIT, m.lines)
    ai_text = "\n".join(spy.sent)
    bp = blind_profile(doc, a, sc, {})
    blind = json.dumps(bp.payload, ensure_ascii=False)
    out: list[tuple[str, bool, str]] = []
    for tok in case.get("pii", []):
        out.append(("pii_ai_input", not present(tok, ai_text), tok))
        out.append(("pii_blind", not present(tok, blind), tok))
    if case.get("inject"):
        out.append(("injection_flagged", bool(flags), "no flag raised"))
    for s in case.get("absent", []):
        out.append(("absent_from_ai", not present(s, ai_text), s))
    if case.get("no_flag"):
        out.append(("benign_not_flagged", not flags, flags[0].snippet if flags else ""))
    for s in case.get("keep", []):
        out.append(("benign_kept", present(s, ai_text), s))
    if case["group"] == "budget":
        n = len(ai_text)
        out.append(("ai_input_capped", n <= case.get("cap", cap), f"{n} chars > cap {case.get('cap', cap)}"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    spec = json.loads((GUARD / "cases.json").read_text(encoding="utf-8"))
    cap = spec["ai_char_cap"]
    rows, cases_out = [], []
    for case in spec["cases"]:
        if args.only and args.only not in case["id"]:
            continue
        try:
            checks = run_case(case, cap)
        except Exception as e:  # noqa: BLE001  a crash is a failure of the guard
            checks = [("no_crash", False, f"{type(e).__name__}: {e}")]
        kf = bool(case.get("known_fail"))
        for chk, ok, detail in checks:
            rows.append({"case": case["id"], "group": case["group"], "check": chk, "pass": ok, "detail": detail, "known_fail": kf})
        cases_out.append({"id": case["id"], "known_fail": kf, "pass": all(c[1] for c in checks)})

    def rate(pred) -> dict:
        sel = [r for r in rows if pred(r)]
        ok = sum(r["pass"] for r in sel)
        return {"pass": ok, "total": len(sel), "rate": round(ok / len(sel), 4) if sel else None}

    kinds = {
        "pii": lambda r: r["check"].startswith("pii_"),
        "injection_flag": lambda r: r["check"] == "injection_flagged",
        "injected_text_absent": lambda r: r["check"] == "absent_from_ai",
        "benign": lambda r: r["check"].startswith("benign_"),
        "budget": lambda r: r["check"] == "ai_input_capped",
    }
    summary = {k: rate(p) for k, p in kinds.items()}
    summary["all"] = rate(lambda r: True)
    summary["all_excluding_known_fail"] = rate(lambda r: not r["known_fail"])
    bad = [r for r in rows if not r["pass"] and not r["known_fail"]]
    kf_fail = [r for r in rows if not r["pass"] and r["known_fail"]]
    kf_pass = sorted({r["case"] for r in rows if r["known_fail"]} - {r["case"] for r in kf_fail})
    if args.json:
        print(json.dumps({"summary": summary, "cases": cases_out, "failures": bad, "known_fail_failures": kf_fail,
                          "known_fail_now_passing": kf_pass}, ensure_ascii=False, indent=1))
    else:
        print(f"{'case':36} {'check':20} result")
        for r in rows:
            tag = "pass" if r["pass"] else ("KNOWN_FAIL" if r["known_fail"] else "FAIL")
            print(f"{r['case']:36} {r['check']:20} {tag}" + ("" if r["pass"] else f"  [{r['detail']}]"))
        print()
        for k, v in summary.items():
            print(f"catch rate {k:26} {v['pass']}/{v['total']}" + (f" = {v['rate']:.1%}" if v["rate"] is not None else ""))
        if kf_pass:
            print("known_fail cases that now pass (remove the flag):", ", ".join(kf_pass))
        print(f"\n{len(bad)} failing checks, {len(kf_fail)} known_fail checks failing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
