#!/usr/bin/env python3
"""Build private Djinni profile PDFs and verify a local-only Silico screening run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

from common import mask as silver_mask
from common import pii_hits

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE = Path.home() / ".local" / "share" / "pragmati-ats" / "private-pilot"
DEFAULT_SOURCE = ROOT / ".agents" / "local" / "silver"
DEFAULT_PORT = 5817
DEFAULT_PROJECT = "ats17-private-silico"
DJINNI = "lang-uk/recruitment-dataset-candidate-profiles-english@86255174c6c3"
FAMILY_QUOTAS = {"backend": 60, "frontend": 18, "data": 14, "devops": 12, "qa": 8, "mobile": 8}
EXPECTED_COUNT = sum(FAMILY_QUOTAS.values())

TECH_ROLE = re.compile(
    r"\b(?:backend|back.end|front.end|frontend|full.stack|software|programmer|developer|devops|sre|tester|"
    r"engineer|qa|sdet|android|ios|flutter|unity|data scientist|data engineer|python|javascript|node\.?js|"
    r"golang|ruby|php|scala|sql|security|java|react|angular|vue|django)\b|(?:\.net\b|c\+\+|c#)",
    re.IGNORECASE,
)
NON_ENG_ROLE = re.compile(
    r"\b(?:sales|recruiter|marketing|copywriter|accountant|business analyst|project manager|product manager|"
    r"designer|support specialist|technical support|talent acquisition|manual testing lead and project manager)\b",
    re.IGNORECASE,
)
CONTACT_LINE = re.compile(
    r"^(?:contact(?: details| me| information)?|e[- ]?mails?|(?:mobile|cell|telephone|phone)(?: number)?|"
    r"(?:personal )?(?:website|portfolio|homepage)|linked\s*in(?: profile)?|github(?: profile)?|"
    r"whatsapp|viber|telegram|skype|signal|discord|wechat|address(?:es)?|"
    r"(?:first |last |full )?name|handles?|messenger|username)\s*[:–—-]",
    re.IGNORECASE,
)
CONTACT_CUE = re.compile(
    r"\b(?:my\s+(?:e[- ]?mail|phone|contact|skype|telegram|whatsapp|viber|discord|github)\b|"
    r"(?:reach|contact|text|call|ping|message)\s+me\s+(?:at|on|via|by)\b|"
    r"(?:mailto|tel):|(?:skype|telegram|whatsapp|viber|discord|wechat)\s+(?:id|handle|username)\b)",
    re.IGNORECASE,
)
EXTRA_CONTACT = re.compile(
    r"(?i)(?:\b(?:mailto|tel):\S+|(?<!\w)@(?=\w)\w+|(?:https?|ftp)\s*:\s*/\s*/\s*\S+|"
    r"\bwww\s*\.\s*\S+|(?:\+\s*)?(?:\(\d{1,4}\)[ -]*)(?:\d[ -]*){6,}\d)"
)
SECTION_TITLES = re.compile(
    r"^(?:work experience|professional experience|employment|experience|education|certifications?|projects?|"
    r"technical skills?|key skills?|skills?|technologies|technology stack|responsibilities|achievements|"
    r"highlights|languages?|qualifications?|looking for)\s*:?$", re.IGNORECASE,
)

JOB_TITLE = "Backend Engineer · Private Pilot"
JD = {
    "title": JOB_TITLE,
    "unit": "Private pilot",
    "criteria": {
        "role_family": "backend",
        "required_years": 4,
        "must_haves": [
            {"id": "m1", "text": "Backend development with Java and Spring", "keywords": ["java", "spring|spring boot"]},
            {"id": "m2", "text": "API development", "keywords": ["api|rest|grpc"]},
            {"id": "m3", "text": "Relational databases", "keywords": ["sql|postgresql|mysql"]},
        ],
        "skills": ["java", "spring", "postgresql", "docker", "kafka", "git"],
        "nice_to_haves": [
            {"id": "n1", "text": "Event-driven services", "keywords": ["kafka|rabbitmq"]},
            {"id": "n2", "text": "Container orchestration", "keywords": ["kubernetes|k8s"]},
        ],
    },
}


@dataclass
class Profile:
    source_id: str
    source_row: int
    title: str
    experience: float
    family: str
    lines: list[str]
    raw_shingles: set[bytes]
    masked_shingles: set[bytes]


def private_state(directory: Path) -> Path:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if directory.is_symlink() or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("The pilot state path must be an owner-only directory.")
    return directory.resolve()


def read_stack_env(state: Path) -> dict[str, str]:
    env = {}
    for line in (state / "stack.env").read_text(encoding="utf-8").splitlines():
        key, value = line.split("=", 1)
        env[key] = value
    return env


def loopback_origin(port: int) -> str:
    if not 1024 <= port <= 65535:
        raise ValueError("Use a local TCP port between 1024 and 65535.")
    return f"http://127.0.0.1:{port}"


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_private(path: Path, text: str) -> None:
    temporary = path.with_suffix(".new")
    with temporary.open("x", encoding="utf-8") as output:
        output.write(text)
    temporary.replace(path)


def json_text(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def clean_lines(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text.replace("\r\n", "\n").replace("\r", "\n"))
    normalized = "".join(c for c in normalized if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf"})
    return [re.sub(r"\s+", " ", line).strip() for line in normalized.splitlines()]


def scrub(lines: list[str], mask_pipeline) -> list[str]:
    from ats_core.pipeline.parse import Line, ParsedDoc

    filtered = [
        "[CONTACT REMOVED]" if CONTACT_LINE.search(line) or CONTACT_CUE.search(line) else line
        for line in lines
    ]
    cleaned = [silver_mask(EXTRA_CONTACT.sub("[CONTACT REMOVED]", line)) for line in filtered]
    doc = ParsedDoc([Line(f"p1.L{i}", 1, i, line) for i, line in enumerate(cleaned, 1)], 1, False)
    return [line.text for line in mask_pipeline(doc).lines]


def residual_contact(text: str, find_pii) -> bool:
    return bool(pii_hits(text) or EXTRA_CONTACT.search(text) or CONTACT_CUE.search(text) or find_pii(text))


def shingles(text: str) -> set[bytes]:
    words = re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())
    return {
        hashlib.blake2b(" ".join(words[i:i + 5]).encode(), digest_size=8).digest()
        for i in range(max(0, len(words) - 4))
    }


def overlaps(fingerprint: set[bytes], other: set[bytes]) -> bool:
    smaller = min(len(fingerprint), len(other))
    return smaller >= 40 and len(fingerprint & other) / smaller >= 0.78


def sources(source: Path, fonts: tuple) -> tuple[list[Profile], list[tuple[str, bytes, int]], Counter]:
    from ats_core.pipeline.mask import find_pii, mask
    from pool import classify

    pool = read_rows(source / "pool.jsonl")
    pool_ids = {row["id"] for row in pool}
    pool_hashes = [shingles(row["text"]) for row in pool]
    public = read_rows(source / "public_cvs.jsonl")
    # Stable across source file order, with no preference for whichever candidate scores higher.
    public.sort(key=lambda row: hashlib.sha256(f"private-silico-v1:{row['id']}".encode()).digest())
    verified: list[Profile] = []
    documents: list[tuple[str, bytes, int]] = []
    counts: Counter = Counter()
    used_ids: set[str] = set()
    used_rows: set[int] = set()
    seen_bodies: set[str] = set()
    seen_families: Counter = Counter()
    regular, bold = fonts

    for row in public:
        counts["source_rows_examined"] += 1
        source_id, row_number = row["id"], row["source_row"]
        if row["source"] != DJINNI or source_id in pool_ids or source_id in used_ids or row_number in used_rows:
            counts["source_or_id_excluded"] += 1
            continue
        title = " ".join(clean_lines(row["role_hint"]))
        if not TECH_ROLE.search(title) or NON_ENG_ROLE.search(title) or len(title) > 96:
            continue
        family, _ = classify(row["text"], title)
        if family == "fullstack":
            family = "frontend"
        if family not in FAMILY_QUOTAS or seen_families[family] >= FAMILY_QUOTAS[family]:
            continue

        raw_fingerprint = shingles(row["text"])
        if any(overlaps(raw_fingerprint, other) for other in pool_hashes):
            counts["benchmark_near_duplicate_excluded"] += 1
            continue
        raw_lines = clean_lines(row["text"])
        body = scrub(raw_lines, mask)
        safe_title = silver_mask(EXTRA_CONTACT.sub("[CONTACT REMOVED]", title))
        safe_body = "\n".join(body)
        combined = f"{safe_title}\n{safe_body}"
        if residual_contact(combined, find_pii):
            counts["residual_privacy_excluded"] += 1
            continue
        word_count = len(re.findall(r"\w+", safe_body))
        if not 100 <= word_count <= 650:
            counts["length_excluded"] += 1
            continue
        if any(not regular.has_glyph(ord(char)) for char in combined if not char.isspace()) or any(
            not bold.has_glyph(ord(char)) for char in safe_title if not char.isspace()
        ):
            counts["unsupported_font_excluded"] += 1
            continue
        digest = hashlib.sha256(" ".join(safe_body.casefold().split()).encode()).hexdigest()
        masked_fingerprint = shingles(safe_body)
        if digest in seen_bodies or any(
            overlaps(raw_fingerprint, candidate.raw_shingles) or overlaps(masked_fingerprint, candidate.masked_shingles)
            for candidate in verified
        ):
            counts["pilot_duplicate_excluded"] += 1
            continue
        if any(overlaps(masked_fingerprint, other) for other in pool_hashes):
            counts["benchmark_near_duplicate_excluded"] += 1
            continue

        candidate = Profile(source_id, row_number, safe_title, float(row["years_hint"]), family,
                            body, raw_fingerprint, masked_fingerprint)
        try:
            document = render(candidate, len(verified) + 1, fonts)
        except ProfileLayoutError:
            counts["pdf_preflight_excluded"] += 1
            continue
        used_ids.add(source_id)
        used_rows.add(row_number)
        seen_bodies.add(digest)
        verified.append(candidate)
        documents.append(document)
        seen_families[family] += 1
        if len(verified) == EXPECTED_COUNT:
            break

    if seen_families != Counter(FAMILY_QUOTAS):
        raise ValueError(f"Could not fill the private profile mix: {dict(seen_families)}.")
    return verified, documents, counts


class ProfileLayoutError(ValueError):
    pass


def wrap(line: str, font, size: float, width: float):
    current = ""
    for word in line.split():
        if font.text_length(word, fontsize=size) > width:
            raise ProfileLayoutError("A profile contains an unbreakable over-width word.")
        combined = f"{current} {word}" if current else word
        if font.text_length(combined, fontsize=size) > width:
            yield current
            current = word
        else:
            current = combined
    if current:
        yield current


def render(profile: Profile, number: int, fonts: tuple) -> tuple[str, bytes, int]:
    import pymupdf
    from ats_core.pipeline.mask import find_names, find_pii
    from ats_core.pipeline.parse import nfc, parse_file, screen

    letter1, letter2 = divmod(number - 1, 26)
    alias = f"Engineer {chr(65 + letter1)}{chr(65 + letter2)}"
    filename = f"Engineer-{number:03}.pdf"
    regular, bold = fonts
    palette = [(0.08, 0.30, 0.40), (0.17, 0.36, 0.26), (0.33, 0.19, 0.28)]
    accent = palette[(number - 1) % len(palette)]
    ink = (0.12, 0.17, 0.21)
    muted = (0.30, 0.35, 0.39)
    left, right, bottom = 55, 540, 773

    with pymupdf.open() as doc:
        def new_page():
            page = doc.new_page(width=595, height=842)
            page.insert_font(fontname="PilotRegular", fontbuffer=regular.buffer)
            page.insert_font(fontname="PilotBold", fontbuffer=bold.buffer)
            page.insert_text((left, 39), "ENGINEERING PROFILE", fontname="PilotBold", fontsize=9, color=accent)
            page.insert_text((left, 816), "Private Silico pilot   /   Candidate-submitted profile", fontname="PilotRegular",
                             fontsize=8, color=muted)
            page.insert_text((right - 18, 816), str(len(doc)), fontname="PilotRegular", fontsize=8, color=muted)
            return page

        page = new_page()
        page.insert_text((left, 82), f"Candidate: {alias}", fontname="PilotBold", fontsize=27, color=ink)
        y = 105
        for title_line in wrap(profile.title, regular, 14, right - left):
            page.insert_text((left, y), title_line, fontname="PilotRegular", fontsize=14, color=accent)
            y += 18
        year_unit = "year" if profile.experience == 1 else "years"
        reported = f"Reported experience: {profile.experience:g} {year_unit}"
        page.insert_text((left, y + 5), reported, fontname="PilotRegular", fontsize=10, color=muted)
        page.draw_line((left, y + 18), (right, y + 18), color=accent, width=0.7)
        page.insert_text((left, y + 42), "Profile and experience", fontname="PilotBold", fontsize=13, color=ink)
        y += 64
        expected_words = []
        for line in profile.lines:
            if not line:
                y += 5
                continue
            heading = bool(SECTION_TITLES.fullmatch(line))
            font, font_name = (bold, "PilotBold") if heading else (regular, "PilotRegular")
            if heading:
                y += 6
            wrapped = list(wrap(line, font, 10.25, right - left))
            if heading and y + 25 > bottom:
                page, y = new_page(), 65
            for text in wrapped:
                if y > bottom:
                    page, y = new_page(), 65
                page.insert_text((left, y), text, fontname=font_name, fontsize=10.25, color=ink)
                expected_words.extend(nfc(text).split())
                y += 14
        doc.set_metadata({"title": alias, "subject": "Masked engineering profile", "author": "", "keywords": ""})
        doc.subset_fonts()
        binary = doc.tobytes(garbage=4, deflate=True)
        page_count = len(doc)

    parsed = parse_file(filename, binary)
    content = [line.text for line in parsed.lines if line.zone == ""]
    start = content.index("Profile and experience") + 1
    actual_words = " ".join(content[start:]).split()
    if expected_words != actual_words:
        raise ProfileLayoutError("The ATS PDF parser did not round-trip the source body.")
    if (parsed.needs_ocr or parsed.hidden_spans or find_names(parsed.lines)[:1] != [alias]
            or any(residual_contact(line.text, find_pii) for line in parsed.lines)
            or screen(filename, binary) is not None):
        raise ProfileLayoutError("A rendered profile failed ATS readability or privacy checks.")
    return filename, binary, page_count


def prepare(state: Path, source: Path) -> None:
    import pymupdf

    pdf_dir = state / "pdfs"
    if pdf_dir.exists() or (state / "profiles.json").exists():
        raise ValueError("The private PDF set already exists. Keep it for repeat imports.")
    fonts = tuple(pymupdf.Font(name) for name in ("helv", "hebo"))
    profiles, documents, exclusions = sources(source, fonts)
    pdf_dir.mkdir(mode=0o700)
    manifest = {}
    for profile, (filename, data, _) in zip(profiles, documents, strict=True):
        with (pdf_dir / filename).open("xb") as output:
            output.write(data)
        manifest[filename] = {"source_id": profile.source_id, "source_row": profile.source_row,
                              "sha256": hashlib.sha256(data).hexdigest()}
    write_private(state / "profiles.json", json_text(manifest))
    aggregate = {"count": len(documents), "family_quota": FAMILY_QUOTAS,
                 "source_revision": DJINNI, "exclusions": dict(exclusions),
                 "page_counts": dict(Counter(pages for _, _, pages in documents))}
    write_private(state / "preparation.json", json_text(aggregate))
    print(json_text(aggregate), end="")


def checked(response, status: int):
    if response.status_code != status:
        raise ValueError(f"Local ATS request failed with HTTP {response.status_code}, expected {status}.")
    return response.json()


def verify_rows(client, job: str) -> dict:
    path = f"/api/jobs/{job}/ranked"
    ranked = checked(client.get(path), 200)
    rows = ranked["rows"]
    ids = {row["candidate_id"] for row in rows}
    cv_ids = {row["cv_id"] for row in rows}
    bands = Counter(row["band"] for row in rows)
    if len(rows) != len(ids) or len(rows) != len(cv_ids) or len(rows) != EXPECTED_COUNT:
        raise ValueError(f"Ranked count {len(rows)}, distinct candidates {len(ids)}, distinct CVs {len(cv_ids)}.")
    aliases = {row.get("display_name") for row in rows}
    if len(aliases) != EXPECTED_COUNT or any(not re.fullmatch(r"Engineer [A-Z]{2}", name or "") for name in aliases):
        raise ValueError("Ranked rows do not have the expected distinct private aliases.")
    if any(row["source_type"] != "external_direct" or row["ingest"] != "complete"
           or "duplicate" in row.get("flags", ()) for row in rows):
        raise ValueError("Ranked rows failed source, completeness or duplicate checks.")
    for band in bands:
        filtered = checked(client.get(path, params={"band": band}), 200)["rows"]
        if {row["cv_id"] for row in filtered} != {row["cv_id"] for row in rows if row["band"] == band}:
            raise ValueError("Band filter profiles differ from the rank results.")
        evidence = checked(client.get(f"/api/cvs/{filtered[0]['cv_id']}", params={"job_id": job}), 200)
        if not evidence["masked_lines"] or not evidence["score"]["parts"]:
            raise ValueError("A checked evidence view could not load.")
    reweighted = checked(client.get(path, params={"w_must": 35, "w_years": 35, "w_skills": 20, "w_nice": 10}), 200)
    if {row["cv_id"] for row in reweighted["rows"]} != cv_ids or reweighted["cost_usd"] != 0:
        raise ValueError("Rank reweighting changed the candidate set or incurred cost.")
    return {"ranked": len(rows), "distinct_candidates": len(ids), "distinct_cvs": len(cv_ids),
            "bands": dict(bands), "screened_by": dict(Counter(row["screened_by"] for row in rows)),
            "evidence_bands_verified": len(bands), "reweight_cost_usd": reweighted["cost_usd"]}


def exercise(state: Path, verify_only: bool) -> None:
    import httpx

    # Do not use proxies, redirects, or a caller-provided destination for profile data.
    stack = read_stack_env(state)
    origin = loopback_origin(int(stack["PILOT_PORT"]))
    password = (state / "owner-password").read_text(encoding="utf-8").strip()
    with httpx.Client(base_url=origin, trust_env=False, follow_redirects=False, timeout=90,
                      auth=("owner", password)) as client:
        health = checked(client.get("/api/health"), 200)
        if (health["tenant_theme"], health["ai_mode"], health["commit"]) != ("silico", "mock", stack["PILOT_BUILD_ID"]):
            raise ValueError("Unexpected local ATS tenant, AI mode or build.")
        session = checked(client.post("/api/session", json={"role": "recruiter"}), 200)
        if session["role"] != "recruiter":
            raise ValueError("The local ATS did not grant the requested role.")
        jobs = checked(client.get("/api/jobs"), 200)
        if jobs and (len(jobs) != 1 or jobs[0]["title"] != JOB_TITLE):
            raise ValueError("Unexpected jobs in the dedicated pilot ATS.")

        if jobs:
            job = jobs[0]["id"]
        elif verify_only:
            raise ValueError("The pilot demand has not been imported.")
        else:
            manifest = json.loads((state / "profiles.json").read_text(encoding="utf-8"))
            if len(manifest) != EXPECTED_COUNT:
                raise ValueError("The private profile manifest is incomplete.")
            files = []
            for filename, entry in manifest.items():
                if not re.fullmatch(r"Engineer-[0-9]{3}\.pdf", filename):
                    raise ValueError("The private manifest includes an unexpected filename.")
                binary = (state / "pdfs" / filename).read_bytes()
                if hashlib.sha256(binary).hexdigest() != entry["sha256"]:
                    raise ValueError("A private profile differs from its manifest.")
                files.append(("files[]", (filename, binary, "application/pdf")))

            job = checked(client.post("/api/jobs", json=JD), 201)["id"]
            launched = checked(client.post(f"/api/jobs/{job}/cvs", files=files), 202)
            if launched.get("skipped"):
                raise ValueError(f"ATS skipped {len(launched['skipped'])} private PDFs.")
            run_id = launched["run_id"]
            previous = time.monotonic()
            while time.monotonic() - previous < 240:
                run = checked(client.get(f"/api/runs/{run_id}"), 200)
                if run["status"] in {"done", "partial"}:
                    break
                time.sleep(1)
            else:
                raise ValueError("Timed out waiting for the private screening run.")
            if (run["status"] != "done" or run["done"] != EXPECTED_COUNT or run["total"] != EXPECTED_COUNT
                    or any(item["stage"] != "scored" or item["ingest"] != "complete" for item in run["items"])):
                stage_counts = dict(Counter((item["stage"], item["ingest"]) for item in run["items"]))
                raise ValueError(f"Incomplete private run ({run['done']}/{run['total']}). {stage_counts}")
            write_private(state / "run.json", json_text({"run_id": run_id, "status": run["status"], "completed": run["done"],
                                                       "mock_meter_cost_usd": run["cost_usd"]}))

        result = verify_rows(client, job)
        result["ai_mode"] = health["ai_mode"]
        result["commit"] = health["commit"]
        result["job_url"] = urljoin(origin, f"/jobs/{job}")
        write_private(state / "verified.json", json_text(result))
        print(json_text(result), end="")


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "import", "verify"))
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    args = parser.parse_args()
    state = private_state(args.state)
    sys.path.insert(0, str(ROOT / "core"))
    if args.command == "prepare":
        prepare(state, args.source)
    else:
        exercise(state, args.command == "verify")


if __name__ == "__main__":
    main()
