"""File parsing: PDF (PyMuPDF), txt/md, docx. Stable line ids `p{page}.L{n}`."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree

HEADER_FRAC = 0.055
FOOTER_FRAC = 0.94
BAND_FRAC = 0.10
MIN_TEXT_CHARS = 10
TINY_FONT = 3.0
NEAR_WHITE = 240


@dataclass
class Line:
    id: str  # "p1.L14"
    page: int
    n: int
    text: str
    zone: str = ""  # "" | "header" | "footer" (blind redaction strips these)


@dataclass
class ParsedDoc:
    lines: list[Line]
    pages: int
    needs_ocr: bool
    hidden_spans: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def nfc(s: str) -> str:
    s = unicodedata.normalize("NFC", s).replace(" ", " ").replace("\u200b", "")
    return re.sub(r"[ \t]+", " ", s).strip()


MAX_BYTES = 10 * 1024 * 1024
UNREADABLE_REASONS = {
    "unsupported_type": "This file type cannot be read automatically (photo, .doc, .zip, .hwp). A person needs to open it.",
    "encrypted": "The PDF is password-protected. Ask the candidate for an unlocked copy.",
    "unreadable": "The file could not be opened. A person needs to check it.",
    "too_large": "The file is larger than 10 MB. A person needs to check it.",
}


def unreadable(reason: str, pages: int = 0) -> ParsedDoc:
    """No text is ever invented: the CV becomes a Band D row for a person, with a plain reason."""
    return ParsedDoc(lines=[], pages=pages, needs_ocr=True, meta={"unsupported": reason})


def parse_file(filename: str, data: bytes) -> ParsedDoc:
    name = filename.lower()
    if len(data) > MAX_BYTES:
        return unreadable("too_large")
    if name.endswith(".pdf"):
        return _parse_pdf(data) if data[:1024].lstrip().startswith(b"%PDF") else unreadable("unreadable")
    if name.endswith(".docx"):
        return _parse_docx(data)
    if name.endswith((".txt", ".md")):
        return _parse_text(data)
    return unreadable("unsupported_type")


def _parse_text(data: bytes) -> ParsedDoc:
    try:
        text = (data.decode("utf-16") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return unreadable("unsupported_type")
    if "\x00" in text:
        return unreadable("unsupported_type")
    lines: list[Line] = []
    n = 0
    for raw in text.splitlines():
        t = nfc(raw)
        if not t:
            continue
        n += 1
        lines.append(Line(f"p1.L{n}", 1, n, t))
    return ParsedDoc(lines=lines, pages=1, needs_ocr=not lines)


def _parse_docx(data: bytes) -> ParsedDoc:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ElementTree.fromstring(z.read("word/document.xml"))
    except Exception:  # noqa: BLE001
        return unreadable("unsupported_type" if not zipfile.is_zipfile(io.BytesIO(data)) else "unreadable", 1)
    lines: list[Line] = []
    n = 0
    for p in root.iter(f"{ns}p"):
        t = nfc("".join(x.text or "" for x in p.iter(f"{ns}t")))
        if t:
            n += 1
            lines.append(Line(f"p1.L{n}", 1, n, t))
    return ParsedDoc(lines=lines, pages=1, needs_ocr=not lines)


def _is_hidden(span: dict) -> bool:
    c = span.get("color", 0)
    r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
    return min(r, g, b) >= NEAR_WHITE or span.get("size", 10) < TINY_FONT


def _parse_pdf(data: bytes) -> ParsedDoc:
    import pymupdf as fitz  # PyMuPDF

    try:
        pdf = fitz.open(stream=data, filetype="pdf")
    except Exception:  # noqa: BLE001
        return unreadable("unreadable")
    if pdf.needs_pass or pdf.is_encrypted:
        pdf.close()
        return unreadable("encrypted")
    lines: list[Line] = []
    hidden: list[str] = []
    for pno, page in enumerate(pdf, start=1):
        h = page.rect.height or 842
        d = page.get_text("dict", sort=True)
        n = 0
        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for ln in block.get("lines", []):
                vis, hid = [], []
                for sp in ln.get("spans", []):
                    (hid if _is_hidden(sp) else vis).append(sp.get("text", ""))
                ht = nfc("".join(hid))
                if ht:
                    hidden.append(ht)
                t = nfc("".join(vis))
                if not t:
                    continue
                n += 1
                _, y0, _, y1 = ln["bbox"]
                zone = "header" if y1 <= HEADER_FRAC * h else "footer" if y0 >= FOOTER_FRAC * h else ""
                lines.append(Line(f"p{pno}.L{n}", pno, n, t, zone))
        _ = h
    pages = len(pdf)
    _mark_repeats(lines, pdf, pages)
    meta = {k: v for k, v in (pdf.metadata or {}).items() if v}
    pdf.close()
    visible = sum(len(ln.text) for ln in lines)
    return ParsedDoc(lines=lines, pages=pages, needs_ocr=visible < MIN_TEXT_CHARS or not any(not ln.zone for ln in lines), hidden_spans=hidden, meta=meta)


def _mark_repeats(lines: list[Line], pdf, pages: int) -> None:
    """Page numbers and lines repeated on >=2 pages inside the top/bottom band are header/footer."""
    for ln in lines:
        if re.fullmatch(r"(?i)(page\s*)?\d+(\s*(/|of)\s*\d+)?", ln.text) and pages > 1 and ln.n <= 2:
            ln.zone = ln.zone or "footer"
    if pages < 2:
        return
    seen: dict[str, set[int]] = {}
    for ln in lines:
        seen.setdefault(ln.text, set()).add(ln.page)
    per_page: dict[int, list[Line]] = {}
    for ln in lines:
        per_page.setdefault(ln.page, []).append(ln)
    for pls in per_page.values():
        k = max(1, round(len(pls) * BAND_FRAC))
        for ln in pls[:k] + pls[-k:]:
            if len(seen[ln.text]) >= 2 and not ln.zone:
                ln.zone = "header" if ln in pls[:k] else "footer"
