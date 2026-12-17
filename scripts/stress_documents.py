"""Deterministic synthetic CVs for stress_capacity. No fixture or personal data."""

import hashlib
import io
import random
import textwrap
import zipfile
from collections import Counter
from contextlib import closing
from xml.sax.saxutils import escape

import pymupdf

ROLES = (
    ("Backend Engineer", "managed the fulfilment API", "Java, PostgreSQL, Kafka, Docker"),
    ("Data Engineer", "moved nightly reporting to scheduled pipelines", "Python, SQL, dbt, Airflow"),
    (
        "Credit Risk Analyst",
        "reviewed SME applications and cash flow",
        "Excel, KYC, credit risk, financial analysis",
    ),
    ("Platform Engineer", "maintained deployment pipelines", "Go, Linux, Kubernetes, Terraform"),
    ("Front-End Developer", "rebuilt the customer onboarding portal", "React, TypeScript, Cypress, HTML"),
    (
        "Branch Operations Manager",
        "managed branch operations and reconciliations",
        "KYC, people management, Excel, audit",
    ),
    ("QA Engineer", "built checkout and payments regression suites", "Playwright, JavaScript, SQL, JMeter"),
    ("Software Engineer", "maintained the service desk integrations", "Python, Redis, Git, REST API"),
)
EMPLOYERS = ("Briarwell", "Blueborough", "Mapleridge", "Cedarspan", "Archive Bay", "Grovefield")
WORK = (
    ("reconciled records after vendor imports", "cases a month"),
    ("automated release checks and tracked rollout errors", "deployments a quarter"),
    ("documented incident response with operations staff", "support requests a week"),
    ("set up weekly exception reports for the review team", "transactions a week"),
    ("mapped requirements to test cases and rollout controls", "customers a month"),
    ("piloted a better escalation process with regional staff", "accounts a quarter"),
    ("maintained uptime and response-time reviews with clients", "teams across two sites"),
    ("helped plan data retention and recovery exercises", "users a month"),
    ("ran an audit of duplicate records and missing identifiers", "records in the pilot"),
    ("tested migration playbooks and trained the support team", "departments per rollout"),
)
GIVEN = ("Avery", "Quinn", "Bao", "An", "Morgan", "Jules", "Casey", "Nhi", "River", "Jamie")
FAMILY = ("Reed", "Tran", "Phan", "Rowan", "Brooks", "Mai", "Wells", "Ly", "Nguyen", "Sato")


def cv_lines(i):
    rng = random.Random(901771 + i)
    name = f"{GIVEN[i % len(GIVEN)]} {FAMILY[(i // len(GIVEN)) % len(FAMILY)]}"
    title, activity, skills = rng.choice(ROLES)
    n_roles = rng.choices((1, 2, 3, 4), (24, 46, 24, 6))[0]
    lines = [
        name,
        f"candidate-{i:05d}@example.invalid",
        title,
        "",
        "PROFILE",
        f"{title} with experience in {rng.choice(('payments', 'retail', 'logistics', 'credit', 'account servicing'))}.",
        f"Selected work: {activity} for a team of {rng.randint(4, 28)}, with written handovers.",
        "",
        "PROFESSIONAL EXPERIENCE",
    ]
    end = 2025
    for position, employer in enumerate(rng.sample(EMPLOYERS, n_roles)):
        start = end - rng.randint(1, 4)
        role = title if position < 2 else f"Associate {title}"
        lines.append(f"{role} | {employer} Services | {start} - {end}")
        end = start
        for task, units in rng.sample(WORK, rng.randint(3, 7)):
            lines.append(f"- {task.capitalize()} for {rng.randint(20, 1100)} {units}.")
        lines.append("")
    lines += [
        "SKILLS",
        skills,
        "",
        "EDUCATION",
        f"{rng.choice(('BSc Information Systems', 'BSc Computer Science', 'BA Economics', 'BBA Finance'))}",
        f"Westmere Institute | {end - 1}",
        "",
        "SELECTED PROJECT",
        f"Presented results from pilot cohort {i:05d}, with {rng.randint(2, 12)} follow-up actions.",
    ]
    if rng.random() < 0.42:
        lines += [
            "",
            "TRAINING",
            rng.choice(("Applied SQL", "Internal Controls", "Secure Design")),
            "English: professional",
        ]
    return lines


def pdf(lines, variant):
    content = [
        part for line in lines for part in textwrap.wrap(line, width=79 if variant % 3 else 65) or [""]
    ]
    lines_per_page = (39, 29, 24, 21)[variant % 4]
    with closing(pymupdf.open()) as doc:
        for n in range(0, len(content), lines_per_page):
            page = doc.new_page(width=595, height=842)
            for row, body in enumerate(content[n : n + lines_per_page]):
                if not body:
                    continue
                heading = body.isupper() or n == row == 0
                page.insert_text(
                    (54, 66 + row * 18),
                    body,
                    fontsize=11 if not heading else 14,
                    fontname="helv" if not heading else "hebo",
                )
        return doc.tobytes(garbage=4, deflate=True, no_new_id=True)


def zip_bytes(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries:
            archive.writestr(
                zipfile.ZipInfo(name, date_time=(2025, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED
            )
    return buffer.getvalue()


def docx(lines):
    root = "http://schemas.openxmlformats.org"
    paragraphs = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>' for line in lines
    )
    return zip_bytes(
        [
            (
                "[Content_Types].xml",
                (
                    f'<Types xmlns="{root}/package/2006/content-types">'
                    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                    '<Default Extension="xml" ContentType="application/xml"/>'
                    '<Override PartName="/word/document.xml" '
                    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                    "</Types>"
                ),
            ),
            (
                "_rels/.rels",
                (
                    f'<Relationships xmlns="{root}/package/2006/relationships">'
                    f'<Relationship Id="rId1" Type="{root}/officeDocument/2006/relationships/officeDocument"'
                    ' Target="word/document.xml"/></Relationships>'
                ),
            ),
            (
                "word/document.xml",
                (
                    f'<w:document xmlns:w="{root}/wordprocessingml/2006/main">'
                    f"<w:body>{paragraphs}<w:sectPr/></w:body></w:document>"
                ),
            ),
        ]
    )


def workload(start, count):
    """60% PDF, 25% DOCX, 15% TXT; package every fourth CV in one ZIP alongside direct uploads."""
    archived, direct = [], []
    formats, checksums = Counter(), set()
    for i in range(start, start + count):
        lines = cv_lines(i)
        bucket = (i * 7) % 20
        if bucket < 12:
            ext, mime, data = "pdf", "application/pdf", pdf(lines, i)
        elif bucket < 17:
            ext = "docx"
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            data = docx(lines)
        else:
            ext, mime, data = "txt", "text/plain", "\n".join(lines).encode()
        name = f"stress-cv-{i:05d}.{ext}"
        formats[ext] += 1
        checksums.add(hashlib.sha256(data).hexdigest())
        if i % 4 == 0:
            archived.append((name, data))
        else:
            direct.append(("files[]", (name, data, mime)))
    if len(checksums) != count:
        raise RuntimeError("Document hashes are not unique")
    if archived:
        direct.append(("files[]", (f"stress-batch-{start:05d}.zip", zip_bytes(archived), "application/zip")))
    info = {
        "formats": dict(formats),
        "zip_members": len(archived),
        "upload_bytes": sum(len(entry[1][1]) for entry in direct),
        "corpus_sha256": hashlib.sha256("".join(sorted(checksums)).encode()).hexdigest(),
    }
    return direct, info
