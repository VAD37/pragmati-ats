"""Render the ten original plain-text CVs as selectable one-page PDFs.

From the repository root: PYTHONPATH=core uv run python fixtures/convert_legacy.py
Pass --check to verify the existing PDFs instead of regenerating them.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from _common import FONT_BOLD, FONT_REG, PDF_DATE, ROOT, H
from ats_core.pipeline.parse import parse_file, screen

PAGE_WIDTH, PAGE_HEIGHT = 595.28, 841.89  # A4, in points
LEFT, RIGHT = 48, PAGE_WIDTH - 48
SECTIONS = {text for headings in H.values() for key, text in headings.items() if key != "contact"}
EXPERIENCE = {headings["exp"] for headings in H.values()}
INK = (0.12, 0.16, 0.19)
MUTED = (0.29, 0.34, 0.37)
PALETTES = {
    "carbon": ((0.13, 0.34, 0.28), (0.82, 0.88, 0.85)),
    "silico": ((0.19, 0.30, 0.50), (0.83, 0.87, 0.92)),
}


@dataclass(frozen=True)
class Style:
    size: float
    lead: float
    bold: bool = False
    indent: float = 0


STYLES = {
    "name": Style(36, 0, bold=True),
    "headline": Style(15, 29),
    "contact": Style(9.6, 15),
    "section": Style(10, 25, bold=True),
    "role": Style(11.7, 21, bold=True),
    "dates": Style(10.1, 16),
    "bullet": Style(10.8, 17, indent=10),
    "body": Style(11, 18),
}


def group_rows(text: str) -> list[tuple[str, str]]:
    """Apply the existing document's section and job hierarchy without rewriting any of it."""
    groups = [group.splitlines() for group in text.strip().split("\n\n") if group.strip()]
    name, headline, *contact = groups[0]
    rows = [("name", name), ("headline", headline), *(("contact", line) for line in contact)]
    section = ""
    for lines in groups[1:]:
        if lines[0] in SECTIONS:
            section, *lines = lines
            rows.append(("section", section))
        if section in EXPERIENCE and lines:
            role, dates, *bullets = lines
            rows.extend((("role", role), ("dates", dates)))
            rows.extend(("bullet", line) for line in bullets)
        else:
            rows.extend(("body", line) for line in lines)
    return rows


def wrap(font: pymupdf.Font, text: str, size: float, width: float) -> list[str]:
    """Measure in points with the fonts embedded in the output PDF."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}" if line else word
        if line and font.text_length(trial, fontsize=size) > width:
            lines.append(line)
            line = word
        else:
            line = trial
        if font.text_length(line, fontsize=size) > width:
            raise ValueError(f"Unbreakable text exceeds the page width: {line}")
    if lines:
        previous = lines[-1].split()
        while len(previous) > 1 and font.text_length(line, fontsize=size) < width * 0.25:
            line = f"{previous.pop()} {line}"
        lines[-1] = " ".join(previous)
    return [*lines, line]


def layout(
    rows: list[tuple[str, str]], fonts: dict[bool, pymupdf.Font], section_gap: float
) -> Iterator[tuple[str, str, Style, float, float]]:
    """Yield draw positions, in reading order. The name and contact stay in the parser's body zone."""
    y, previous = 96.0, ""
    for kind, text in rows:
        style = STYLES[kind]
        x = LEFT + style.indent
        font = fonts[style.bold]
        if kind == "section":
            y += 50 if previous == "contact" else section_gap
        elif previous == "section":
            y += 24
        elif kind == "role" and previous != "section":
            y += 27
        elif kind == "contact" and previous == "headline":
            y += 26
        else:
            y += style.lead
        hang = font.text_length("- ", fontsize=style.size) if kind == "bullet" else 0
        lines = wrap(font, text, style.size, RIGHT - x - hang)
        for index, line in enumerate(lines):
            if index:
                y += style.lead or 40
            yield kind, line, style, x + (hang if index else 0), y
        previous = kind


def render(source: Path) -> tuple[bytes, list[str]]:
    accent, rule = PALETTES[source.parent.name]
    fonts = {
        False: pymupdf.Font(fontfile=str(FONT_REG)),
        True: pymupdf.Font(fontfile=str(FONT_BOLD)),
    }
    rows = group_rows(source.read_text(encoding="utf-8"))
    trial = list(layout(rows, fonts, 0))
    gaps = sum(kind == "section" for kind, _ in rows) - 1
    gap = min(56, (747 - trial[-1][-1]) / gaps)
    if gap < 28:
        raise ValueError(f"{source.name} does not fit the one-page layout")
    placed = list(layout(rows, fonts, gap))
    with pymupdf.open() as document:
        page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        page.insert_font(fontname="regular", fontfile=str(FONT_REG))
        page.insert_font(fontname="bold", fontfile=str(FONT_BOLD))
        page.draw_line((LEFT, 53), (LEFT + 35, 53), color=accent, width=2.3)
        for kind, line, style, x, y in placed:
            color = (
                accent if kind in {"headline", "section"} else MUTED if kind in {"contact", "dates"} else INK
            )
            if kind == "section":
                trailing = x + fonts[True].text_length(line, fontsize=style.size) + 14
                page.draw_line((trailing, y - 3.5), (RIGHT, y - 3.5), color=rule, width=0.65)
            page.insert_text(
                (x, y), line, fontsize=style.size, fontname="bold" if style.bold else "regular", color=color
            )
        document.set_metadata({"creator": "pragmati-fixtures", "creationDate": PDF_DATE, "modDate": PDF_DATE})
        pdf = document.tobytes(garbage=4, deflate=True, no_new_id=True)
    return pdf, [line for _, line, _, _, _ in placed]


def verify(source: Path, pdf: bytes, expected: list[str]) -> int:
    original = parse_file(source.name, source.read_bytes())
    filename = source.with_suffix(".pdf").name
    rendered = parse_file(filename, pdf)
    actual = [line.text for line in rendered.lines]
    if (
        rendered.pages != 1
        or rendered.needs_ocr
        or rendered.hidden_spans
        or any(line.zone for line in rendered.lines)
        or screen(filename, pdf)
        or actual != expected
        or " ".join(actual) != " ".join(line.text for line in original.lines)
    ):
        raise ValueError(f"{filename}: visible PDF text does not match its original source")
    return len(actual) - len(original.lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify generated PDFs without writing")
    args = parser.parse_args()
    for source in sorted((ROOT / "cvs").glob("*/*.txt")):
        destination = ROOT / "legacy_pdf" / source.parent.name / source.with_suffix(".pdf").name
        generated, expected = render(source)
        data = destination.read_bytes() if args.check else generated
        wraps = verify(source, data, expected)
        if not args.check:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        print(f"{destination.relative_to(ROOT)} | 1 page | {wraps} wrapped lines | text verified")


if __name__ == "__main__":
    main()
