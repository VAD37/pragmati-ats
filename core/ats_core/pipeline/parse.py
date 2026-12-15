"""File parsing: PDF (PyMuPDF), txt/md, docx. Stable line ids `p{page}.L{n}`."""

from __future__ import annotations

import io
import re
import time
import unicodedata
import zipfile
import zlib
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
    "too_complex": "The file unpacks to far more than a CV holds. It was not read; a person needs to check it.",
    "too_slow": "Reading the file took too long. It was not read; a person needs to check it.",
}

# M4 caps: the 10 MB limit is on the bytes as sent; these bound what the parsers unpack and how long they run.
MAX_PAGES = 40  # PDF pages read; a longer file is read in part (meta pages_read) and the evidence pane says how many
MAX_ANNOTS = 200  # annotations and form fields read per page
PAGE_CONTENT_MAX = 8 * 1024 * 1024  # one page's drawing instructions, once inflated
EMBED_MAX = 16 * 1024  # an embedded file is read for the injection scan only when it is this small (compressed)
DOCX_XML_MAX = 8 * 1024 * 1024  # word/document.xml once inflated (a long CV is well under 1 MB)
DOCX_PART_MAX = 2 * 1024 * 1024  # comments, notes, properties: larger parts are skipped
DOCX_TOTAL_MAX = 40 * 1024 * 1024  # every member of the .docx together, as the archive declares them
DOCX_RATIO_MAX = 100  # a member over 1 MB that inflates more than 100x is a zip bomb, not a document
PARSE_SECONDS = 30.0  # wall clock for one file, checked between pages, paragraphs and text spans
SCREEN_SECONDS = 10.0  # the upload gate's quick read (screen())


class Refused(Exception):
    """A cap was hit: the file becomes `unreadable(reason)` (a Band D row) or, at the upload gate, a skipped file."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class Clock:
    def __init__(self, seconds: float):
        self.end = time.monotonic() + seconds

    def check(self) -> None:
        if time.monotonic() > self.end:
            raise Refused("too_slow")


def unreadable(reason: str, pages: int = 0) -> ParsedDoc:
    """No text is ever invented: the CV becomes a Band D row for a person, with a plain reason."""
    return ParsedDoc(lines=[], pages=pages, needs_ocr=True, meta={"unsupported": reason})


def parse_file(filename: str, data: bytes, seconds: float = PARSE_SECONDS) -> ParsedDoc:
    """Never raises on a hostile file: past a cap (inflation, page content, time) it is `unreadable` with a plain reason."""
    name = filename.lower()
    if len(data) > MAX_BYTES:
        return unreadable("too_large")
    clock = Clock(seconds)
    try:
        if name.endswith(".pdf"):
            return _parse_pdf(data, clock) if data[:1024].lstrip().startswith(b"%PDF") else unreadable("unreadable")
        if name.endswith(".docx"):
            return _parse_docx(data, clock)
        if name.endswith((".txt", ".md")):
            return _parse_text(data)
    except Refused as e:
        return unreadable(e.reason)
    return unreadable("unsupported_type")


# ---- the upload gate: is this a CV at all? ------------------------------------------------------------------------
NOT_A_CV = "not a CV: no work history, dates or contact found"
NOT_TEXT = "not a CV: the file is not text"
SKIP_REASONS = {"too_complex": "refused: unpacks to far more than a CV holds", "too_slow": "refused: took too long to read"}
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)\+?\d[\d ().-]{7,}\d(?!\d)")
_LINK = re.compile(r"(?i)\b(linkedin|github|gitlab)\.com/")
_YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)")
_SECTION = re.compile(
    r"(?i)\b(experience|employment|work history|career|education|skills?|projects?|qualifications?|certifications?|profile|summary|"
    r"objective|university|college|degree|bachelor|master|engineer|developer|analyst|manager|intern|"
    r"kinh nghi[eệ]m|h[oọ]c v[aấ]n|k[yỹ] n[aă]ng|c[oô]ng vi[eệ]c|d[uự] [aá]n|m[uụ]c ti[eê]u|đ[aạ]i h[oọ]c|ch[uứ]ng ch[iỉ]|tr[iì]nh đ[oộ])\b")


def looks_like_cv(text: str) -> bool:
    """The upload gate's rule: at least two of three kinds of CV evidence: a contact (email, phone, profile link), a year
    (1950-2049), a CV word (a section heading or a job word, English or Vietnamese). A grocery list or a note has at most one."""
    kinds = (bool(_EMAIL.search(text) or _PHONE.search(text) or _LINK.search(text)), bool(_YEAR.search(text)), bool(_SECTION.search(text)))
    return len(text) >= MIN_TEXT_CHARS and sum(kinds) >= 2


def screen(filename: str, data: bytes, seconds: float = SCREEN_SECONDS) -> str | None:
    """Upload gate (imports.unpack): a skipped-file reason, or None to let the file in. Quick: text only, no layout analysis.

    Skipped: a .txt/.md that is not text, a file whose readable text is not a CV (looks_like_cv), and a .pdf/.docx past an
    unpack or time cap. Let in for the pipeline to name the problem on a Band D row, as before: other types (photos, .doc),
    files over 10 MB, encrypted, broken or text-less (scanned) files."""
    name = filename.lower()
    if len(data) > MAX_BYTES or not name.endswith((".pdf", ".docx", ".txt", ".md")):
        return None
    clock = Clock(seconds)
    try:
        if name.endswith((".txt", ".md")):
            doc = _parse_text(data)
            if (doc.meta or {}).get("unsupported"):
                return NOT_TEXT
            text = " ".join(ln.text for ln in doc.lines)
            return None if looks_like_cv(text) else NOT_A_CV
        if name.endswith(".pdf"):
            text = _pdf_quick_text(data, clock) if data[:1024].lstrip().startswith(b"%PDF") else None
        else:
            text = _docx_quick_text(data, clock)
    except Refused as e:
        return SKIP_REASONS.get(e.reason)
    except Exception:  # noqa: BLE001  the full parser names the problem on the row
        return None
    if text is None or len(nfc(text)) < MIN_TEXT_CHARS:  # unreadable or a scan: the pipeline's own reason stands
        return None
    return None if looks_like_cv(nfc(text)) else NOT_A_CV


def _pdf_quick_text(data: bytes, clock: Clock) -> str | None:
    import pymupdf as fitz

    try:
        pdf = fitz.open(stream=data, filetype="pdf")
    except Exception:  # noqa: BLE001
        return None
    try:
        if pdf.needs_pass or pdf.is_encrypted:
            return None
        out = []
        for pno in range(min(len(pdf), MAX_PAGES)):
            clock.check()
            page = pdf[pno]
            _page_guard(pdf, page)
            out.append(page.get_text("text", flags=fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_IMAGES))
            if sum(len(t) for t in out) > 4000:  # enough to tell a CV from something else
                break
        return " ".join(out)
    finally:
        pdf.close()


def _docx_quick_text(data: bytes, clock: Clock) -> str | None:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    with z:
        _docx_guard(z)
        try:
            xml = _member(z, "word/document.xml", DOCX_XML_MAX)
        except KeyError:
            return None
    clock.check()
    _no_dtd(xml)
    return " ".join(t.text or "" for t in ElementTree.fromstring(xml).iter(f"{_W}t"))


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


def _member(z: zipfile.ZipFile, name: str, limit: int) -> bytes:
    """One archive member, read at most `limit` bytes (the header's size is not trusted). Over: Refused('too_complex')."""
    with z.open(name) as fh:
        b = fh.read(limit + 1)
    if len(b) > limit:
        raise Refused("too_complex")
    return b


def _docx_guard(z: zipfile.ZipFile) -> None:
    """Refuse a .docx whose members, as declared, unpack past DOCX_TOTAL_MAX or inflate like a zip bomb."""
    infos = z.infolist()
    if len(infos) > 2000 or sum(i.file_size for i in infos) > DOCX_TOTAL_MAX:
        raise Refused("too_complex")
    if any(i.file_size > 1024 * 1024 and i.file_size > DOCX_RATIO_MAX * max(i.compress_size, 1) for i in infos):
        raise Refused("too_complex")


def _no_dtd(xml: bytes) -> None:
    if b"<!DOCTYPE" in xml[:4096] or b"<!ENTITY" in xml[:65536]:  # Word never writes a DTD; entities are an expansion trick
        raise Refused("unreadable")


def _parse_docx(data: bytes, clock: Clock | None = None) -> ParsedDoc:
    clock = clock or Clock(PARSE_SECONDS)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            _docx_guard(z)
            xml = _member(z, "word/document.xml", DOCX_XML_MAX)
            _no_dtd(xml)
            root = ElementTree.fromstring(xml)
            meta = _docx_meta(z)
    except Refused:
        raise
    except Exception:  # noqa: BLE001
        return unreadable("unsupported_type" if not zipfile.is_zipfile(io.BytesIO(data)) else "unreadable", 1)
    lines: list[Line] = []
    hidden: list[str] = []
    n = 0
    for k, p in enumerate(root.iter(f"{_W}p")):
        if k % 200 == 0:
            clock.check()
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
            raw = _member(z, name, DOCX_PART_MAX)
            _no_dtd(raw)
            root = ElementTree.fromstring(raw)
        except Exception:  # noqa: BLE001, S112  (a part past its cap is skipped, not read)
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


def _page_guard(pdf, page) -> None:
    """Refuse a page whose drawing instructions inflate past PAGE_CONTENT_MAX (a 10 MB PDF can hold gigabytes of them).
    Flate streams are inflated here with a bound; other filters count at their stored size."""
    total = 0
    for x in page.get_contents():
        try:
            filt = str(pdf.xref_get_key(x, "Filter")[1] or "")
            raw = pdf.xref_stream_raw(x) or b""
        except Exception:  # noqa: BLE001, S112
            continue
        if filt == "/FlateDecode":
            try:
                total += len(zlib.decompressobj().decompress(raw, PAGE_CONTENT_MAX - total + 1))
            except zlib.error:
                total += len(raw)
        else:
            total += len(raw)
        if total > PAGE_CONTENT_MAX:
            raise Refused("too_complex")


def _hidden_rects(page, clock: Clock | None = None) -> list[tuple]:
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
    for k, ts in enumerate(trace):
        if clock is not None and k % 64 == 0:
            clock.check()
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
        for k, a in enumerate(page.annots() or []):
            if k >= MAX_ANNOTS:
                break
            if a.type[0] == 1 and not (a.info.get("content") or "").strip():  # link: no text
                continue
            rects.append(tuple(a.rect))
            info = a.info or {}
            texts += [str(info.get(k) or "") for k in ("content", "title", "subject", "name")]
            try:
                texts.append(a.get_text())
            except Exception:  # noqa: BLE001, S110
                pass
        for k, w in enumerate(page.widgets() or []):
            if k >= MAX_ANNOTS:
                break
            rects.append(tuple(w.rect))
            texts += [str(w.field_value or ""), str(w.field_name or ""), str(getattr(w, "field_label", "") or "")]
    except Exception:  # noqa: BLE001, S110
        pass
    return rects, [t for t in (nfc(x) for x in texts) if t]


def _parse_pdf(data: bytes, clock: Clock | None = None) -> ParsedDoc:
    import pymupdf as fitz  # PyMuPDF

    clock = clock or Clock(PARSE_SECONDS)
    try:
        pdf = fitz.open(stream=data, filetype="pdf")
    except Exception:  # noqa: BLE001
        return unreadable("unreadable")
    try:
        return _read_pdf(fitz, pdf, clock)
    finally:
        pdf.close()


def _read_pdf(fitz, pdf, clock: Clock) -> ParsedDoc:
    if pdf.needs_pass or pdf.is_encrypted:
        return unreadable("encrypted")
    lines: list[Line] = []
    hidden: list[str] = []
    extra: list[str] = []  # annotation, form, attachment text: scanned, never shown to the AI
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES  # text only: images are never decoded
    for pno in range(1, min(len(pdf), MAX_PAGES) + 1):
        clock.check()
        page = pdf[pno - 1]
        _page_guard(pdf, page)
        h = page.rect.height or 842
        hrects = _hidden_rects(page, clock)
        arects, atexts = _annot_data(page)
        extra += atexts
        d = page.get_text("dict", sort=True, flags=flags)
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
    if pages > MAX_PAGES:
        meta["pages_read"] = MAX_PAGES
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
            info = pdf.embfile_info(name) or {}
            if int(info.get("length") or 0) > EMBED_MAX or int(info.get("size") or 0) > 64 * EMBED_MAX:
                meta[f"attachment_{i}"] = nfc(f"{name} (not read: too large)")[:2000]
                continue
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
