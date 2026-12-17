"""Rebuild the 120 synthetic PDF CVs and 24 editable DOCX alternatives."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pymupdf
from content import HERE, PROJECT_TITLES, Resume, create_resumes
from layout import STYLES, render_pdf

XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PKG_NS = "http://schemas.openxmlformats.org/package/2006"
OFFICE_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CONTENT_TYPES = (
    f'{XML}<Types xmlns="{PKG_NS}/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'wordprocessingml.document.main+xml"/></Types>'
)
RELATIONSHIPS = (
    f'{XML}<Relationships xmlns="{PKG_NS}/relationships">'
    f'<Relationship Id="rId1" Type="{OFFICE_NS}/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)


def docx_paragraph(
    text: str,
    *,
    size: int = 22,
    color: str = "172630",
    bold: bool = False,
    before: int = 0,
    after: int = 90,
    indent: int = 0,
    keep: bool = False,
) -> str:
    return (
        f"<w:p><w:pPr>{'<w:keepNext/>' if keep else ''}"
        f'<w:spacing w:before="{before}" w:after="{after}" w:line="270" w:lineRule="auto"/>'
        f'<w:ind w:left="{indent}"/></w:pPr><w:r><w:rPr>'
        '<w:rFonts w:ascii="Arial" w:hAnsi="Arial"/>'
        f'{"<w:b/>" if bold else ""}<w:color w:val="{color}"/>'
        f'<w:sz w:val="{size}"/></w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    )


def write_docx(cv: Resume, path: Path):
    accent = STYLES[cv.template].accent[1:].upper()
    h = cv.headings
    paragraphs = [
        docx_paragraph(cv.name, size=54, bold=True, color=accent, after=105, keep=True),
        docx_paragraph(cv.title, size=27, bold=True, after=100, keep=True),
        docx_paragraph(f"{cv.email}  ·  {cv.city}", color="485663", after=210),
    ]

    def heading(text: str):
        paragraphs.append(
            docx_paragraph(text.upper(), size=20, bold=True, color=accent, before=175, after=95, keep=True)
        )

    heading(h[0])
    paragraphs.append(docx_paragraph(cv.profile))
    heading(h[1])
    for role in cv.roles:
        paragraphs.append(docx_paragraph(f"{role.title}  ·  {role.company}", bold=True, after=55, keep=True))
        paragraphs.append(docx_paragraph(role.dates, size=20, color="485663", after=65, keep=True))
        for bullet in role.bullets:
            paragraphs.append(docx_paragraph("•  " + bullet, indent=160))
    if cv.project is not None:
        heading(PROJECT_TITLES[cv.locale])
        paragraphs.append(docx_paragraph(cv.project[0], bold=True, keep=True))
        paragraphs.append(docx_paragraph(cv.project[1]))
    heading(h[2])
    paragraphs.append(docx_paragraph(" · ".join(cv.skillset), bold=True))
    paragraphs.append(docx_paragraph(cv.practices))
    heading(h[3])
    paragraphs.append(docx_paragraph(f"{cv.degree}  ·  {cv.school}  ·  {cv.graduation}"))
    heading(h[4])
    paragraphs.append(docx_paragraph("  |  ".join(cv.languages)))
    xml = (
        f'{XML}<w:document xmlns:w="{W_NS}"><w:body>{"".join(paragraphs)}'
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1080" w:right="1080" w:bottom="1000" w:left="1080"/>'
        "</w:sectPr></w:body></w:document>"
    )
    with ZipFile(path, "w") as doc:
        for name, content in (
            ("[Content_Types].xml", CONTENT_TYPES),
            ("_rels/.rels", RELATIONSHIPS),
            ("word/document.xml", xml),
        ):
            entry = ZipInfo(name, (2026, 12, 17, 0, 0, 0))
            doc.writestr(entry, content, compress_type=ZIP_DEFLATED)


def review_selection(resumes: list[Resume], count: int) -> list[Resume]:
    selected = []
    remaining = resumes.copy()
    for _ in range(count):
        resume = min(
            remaining,
            key=lambda cv: (
                sum(cv.template == prior.template for prior in selected),
                sum(cv.job_id == prior.job_id for prior in selected),
                sum(cv.locale == prior.locale for prior in selected),
                sum(cv.docx == prior.docx for prior in selected),
                cv.id,
            ),
        )
        selected.append(resume)
        remaining.remove(resume)
    return sorted(selected, key=lambda cv: (cv.template, cv.id))


def preview(resumes: list[Resume], paths: dict[str, Path], folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    manifest = []
    for cv in review_selection(resumes, 30):
        filename = f"{cv.template + 1}-{STYLES[cv.template].name}-{cv.stem}.png"
        with pymupdf.open(paths[cv.id]) as doc:
            doc[0].get_pixmap(dpi=156, alpha=False).save(folder / filename)
        manifest.append(
            {
                "image": filename,
                "file": paths[cv.id].name,
                "name": cv.name,
                "locale": cv.locale,
                "job_id": cv.job_id,
                "has_docx": cv.docx,
            }
        )
    (folder / "index.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def generate(output: Path, browse: Path | None = None):
    directory = output / "cvs"
    directory.mkdir(parents=True, exist_ok=True)
    resumes = create_resumes()
    entries = []
    paths = {}
    for cv in resumes:
        pdf = directory / f"{cv.stem}.pdf"
        docx = directory / f"{cv.stem}.docx" if cv.docx else None
        render_pdf(cv, pdf)
        paths[cv.id] = pdf
        if docx is not None:
            write_docx(cv, docx)
        entries.append(
            {
                "id": cv.id,
                "display_name": cv.name,
                "email": cv.email,
                "file": pdf.relative_to(output).as_posix(),
                "docx_file": docx.relative_to(output).as_posix() if docx else None,
                "job_id": cv.job_id,
                "role_family": cv.family,
                "title": cv.title,
                "locale": cv.locale,
                "template": STYLES[cv.template].name,
            }
        )
    manifest = json.dumps({"version": 1, "candidates": entries}, ensure_ascii=False, indent=2) + "\n"
    (output / "manifest.json").write_text(manifest, encoding="utf-8")
    if browse:
        preview(resumes, paths, browse)
    print(f"Wrote {len(resumes)} PDFs and {sum(cv.docx for cv in resumes)} DOCX alternatives to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE, help="Directory for the manifest and CVs")
    parser.add_argument("--previews", type=Path, default=None, help="Optional directory for 30 PNG samples")
    args = parser.parse_args()
    generate(args.output, args.previews)
