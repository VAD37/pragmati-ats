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
TINY_FONT_PT = 4.0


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


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MIN_CONTRAST = 1.6  # WCAG ratio below this: text is not readable against its background
LOW_OPACITY = 0.3
TINY_HALF_POINTS = 8  # w:sz is in half-points: 8 = 4 pt


def _lum(rgb) -> float:
    def ch(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(float(x)) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b) -> float:
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _hex_rgb(h: str):
    try:
        return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return None


def _docx_run_hidden(r) -> bool:
    pr = r.find(f"{_W}rPr")
    if pr is None:
        return False
    for tag in ("vanish", "webHidden", "specVanish"):
        e = pr.find(f"{_W}{tag}")
        if e is not None and e.get(f"{_W}val", "true") not in ("0", "false", "off"):
            return True
    for tag in ("sz", "szCs"):
        e = pr.find(f"{_W}{tag}")
        if e is not None and e.get(f"{_W}val", "").isdigit() and int(e.get(f"{_W}val")) <= TINY_HALF_POINTS:
            return True
    c = pr.find(f"{_W}color")
    if c is not None:
        shd = pr.find(f"{_W}shd")
        fill = (shd.get(f"{_W}fill", "auto") if shd is not None else "auto").lower()
        bg = (1.0, 1.0, 1.0) if fill in ("auto", "") else _hex_rgb(fill)
        if (c.get(f"{_W}themeColor") or "").lower() in ("background1", "bg1") and bg == (1.0, 1.0, 1.0):
            return True
        fg = _hex_rgb((c.get(f"{_W}val") or "").lower())
        if fg and bg and _contrast(fg, bg) < MIN_CONTRAST:
            return True
    return False


def _parse_docx(data: bytes) -> ParsedDoc:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = ElementTree.fromstring(z.read("word/document.xml"))
            meta = _docx_meta(z)
    except Exception:  # noqa: BLE001
        return unreadable("unsupported_type" if not zipfile.is_zipfile(io.BytesIO(data)) else "unreadable", 1)
    lines: list[Line] = []
    hidden: list[str] = []
    n = 0
    for p in root.iter(f"{_W}p"):
        vis: list[str] = []
        for r in p.iter(f"{_W}r"):
            t = "".join(x.text or "" for x in r.iter(f"{_W}t"))
            if not t:
                continue
            if _docx_run_hidden(r):
                hidden.append(nfc(t))
            else:
                vis.append(t)
        t = nfc("".join(vis))
        if t:
            n += 1
            lines.append(Line(f"p1.L{n}", 1, n, t))
    hidden = [h for h in hidden if h]
    return ParsedDoc(lines=lines, pages=1, needs_ocr=not lines, hidden_spans=hidden, meta=meta)


def _docx_meta(z: zipfile.ZipFile) -> dict:
    """Comments, footnotes and document properties never reach the AI; the injection scan still reads them."""
    meta: dict = {}
    for name, key in (("word/comments.xml", "comment"), ("word/footnotes.xml", "footnote"), ("word/endnotes.xml", "endnote"),
                      ("docProps/core.xml", "property"), ("docProps/custom.xml", "custom_property")):
        if name not in z.namelist():
            continue
        try:
            root = ElementTree.fromstring(z.read(name))
        except Exception:  # noqa: BLE001, S112
            continue
        txt = nfc(" ".join((e.text or "") for e in root.iter() if e.text and e.text.strip()))
        if txt:
            meta[key] = txt[:2000]
    return meta


def _span_hits(bbox, rects, frac: float = 0.5) -> bool:
    x0, y0, x1, y1 = bbox
    area = max(1e-6, (x1 - x0) * (y1 - y0))
    for r in rects:
        w = min(x1, r[2]) - max(x0, r[0])
        h = min(y1, r[3]) - max(y0, r[1])
        if w > 0 and h > 0 and w * h / area >= frac:
            return True
    return False


def _hidden_rects(page) -> list[tuple]:
    """Bboxes of text a reader cannot see: invisible render mode, no opacity, tiny, off-page, low contrast, painted over."""
    out: list[tuple] = []
    try:
        trace = page.get_texttrace()
        log = page.get_bboxlog()
        draws = [d for d in page.get_drawings() if d.get("fill") is not None and (d.get("fill_opacity") or 1) >= 0.95]
    except Exception:  # noqa: BLE001
        return out
    covers = [(d["seqno"], d["rect"]) for d in draws]
    imgs = [(i, b) for i, (k, b) in enumerate(log) if k in ("fill-image", "fill-shade")]
    page_rect = page.rect
    for ts in trace:
        bb = tuple(ts["bbox"])
        reason = (
            ts.get("type") == 3
            or (ts.get("opacity", 1.0) < LOW_OPACITY)
            or ts.get("size", 10) < TINY_FONT_PT
            or not _span_hits(bb, [tuple(page_rect)], 0.5)
        )
        seq = ts.get("seqno", 0)
        if not reason:
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            bg, over_image = (1.0, 1.0, 1.0), False
            for d in sorted(draws, key=lambda d: d["seqno"]):
                if d["seqno"] < seq and d["rect"].x0 <= cx <= d["rect"].x1 and d["rect"].y0 <= cy <= d["rect"].y1:
                    bg = tuple(d["fill"])
            for i, b in imgs:
                if i < seq and b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
                    over_image = True
            col = ts.get("color")
            if col and len(col) == 3 and not over_image and _contrast(col, bg) < MIN_CONTRAST or any(sq > seq and _span_hits(bb, [tuple(r)], 0.8) for sq, r in covers) or any(i > seq and _span_hits(bb, [b], 0.8) for i, b in imgs):
                reason = True
        if reason:
            out.append(bb)
    return out


def _annot_data(page) -> tuple[list[tuple], list[str]]:
    """Rects and text of annotations and form fields: kept out of the page text, scanned for injection."""
    rects, texts = [], []
    try:
        for a in page.annots() or []:
            if a.type[0] == 1 and not (a.info.get("content") or "").strip():  # link: no text
                continue
            rects.append(tuple(a.rect))
            info = a.info or {}
            texts += [str(info.get(k) or "") for k in ("content", "title", "subject", "name")]
            try:
                texts.append(a.get_text())
            except Exception:  # noqa: BLE001, S110
                pass
        for w in page.widgets() or []:
            rects.append(tuple(w.rect))
            texts += [str(w.field_value or ""), str(w.field_name or ""), str(getattr(w, "field_label", "") or "")]
    except Exception:  # noqa: BLE001, S110
        pass
    return rects, [t for t in (nfc(x) for x in texts) if t]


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
    extra: list[str] = []  # annotation, form, attachment text: scanned, never shown to the AI
    for pno, page in enumerate(pdf, start=1):
        h = page.rect.height or 842
        hrects = _hidden_rects(page)
        arects, atexts = _annot_data(page)
        extra += atexts
        d = page.get_text("dict", sort=True)
        n = 0
        for block in d.get("blocks", []):
            if block.get("type") != 0:
                continue
            for ln in block.get("lines", []):
                vis, hid = [], []
                for sp in ln.get("spans", []):
                    bb = sp.get("bbox")
                    if _is_hidden(sp) or (bb and _span_hits(bb, hrects)):
                        hid.append(sp.get("text", ""))
                    elif bb and arects and _span_hits(bb, arects):
                        extra.append(sp.get("text", ""))
                    else:
                        vis.append(sp.get("text", ""))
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
    pages = len(pdf)
    _mark_repeats(lines, pdf, pages)
    meta = {k: v for k, v in (pdf.metadata or {}).items() if v}
    meta.update(_pdf_extra_meta(pdf, extra))
    pdf.close()
    visible = sum(len(ln.text) for ln in lines)
    return ParsedDoc(lines=lines, pages=pages, needs_ocr=visible < MIN_TEXT_CHARS or not any(not ln.zone for ln in lines), hidden_spans=hidden, meta=meta)


def _pdf_extra_meta(pdf, extra: list[str]) -> dict:
    meta: dict = {}
    extra = [e for e in extra if e.strip()]
    if extra:
        meta["annotations_and_forms"] = nfc(" | ".join(extra))[:4000]
    try:
        xmp = pdf.get_xml_metadata()
        if xmp:
            meta["xmp"] = nfc(re.sub(r"<[^>]+>", " ", xmp))[:2000]
        for i, name in enumerate(pdf.embfile_names()[:5]):
            raw = pdf.embfile_get(name)[:20000]
            meta[f"attachment_{i}"] = nfc(f"{name} " + raw.decode("utf-8", "ignore"))[:2000]
    except Exception:  # noqa: BLE001, S110
        pass
    return meta


def _is_hidden(span: dict) -> bool:
    return span.get("size", 10) < TINY_FONT_PT or span.get("alpha", 255) < LOW_OPACITY * 255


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
