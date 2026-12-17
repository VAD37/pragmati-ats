"""Eight page layouts for the same CV content model."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pymupdf
from content import PROJECT_TITLES, Resume

FONT_DIR = Path(__file__).resolve().parents[1] / "fonts"
W, H = 595.0, 842.0
INK = "#172630"
MUTED = "#485663"
FONTS = {
    "normal": pymupdf.Font(fontfile=str(FONT_DIR / "NotoSansVi-Regular.ttf")),
    "bold": pymupdf.Font(fontfile=str(FONT_DIR / "NotoSansVi-Bold.ttf")),
    "classic": pymupdf.Font("tiro"),
}


@dataclass(frozen=True)
class Style:
    name: str
    accent: str
    tint: str
    margin: float


STYLES = (
    Style("classic", "#24384E", "#EDF1F4", 57),
    Style("field-notes", "#214C57", "#EBF3F2", 45),
    Style("atelier", "#804126", "#F7EEE7", 50),
    Style("modern-band", "#214871", "#E9F1F8", 46),
    Style("ledger", "#3A5634", "#EBF1E9", 46),
    Style("portfolio", "#443871", "#F2EFF7", 45),
    Style("correspondence", "#6D3449", "#F7EFF2", 62),
    Style("split-header", "#155B53", "#E6F2EF", 47),
)


def rgb(token: str) -> tuple[float, ...]:
    return tuple(int(token[i : i + 2], 16) / 255 for i in (1, 3, 5))


@lru_cache(maxsize=1000)
def glyph_width(font: str, char: str) -> float:
    return FONTS[font].text_length(char, fontsize=1)


@lru_cache(maxsize=10000)
def unit_width(font: str, text: str) -> float:
    return sum(glyph_width(font, char) for char in text)


@lru_cache(maxsize=10000)
def wrap(text: str, size: float, width: float, font: str) -> tuple[str, ...]:
    lines = []
    remaining = ""
    for word in text.split(" "):
        if not word:
            continue
        if unit_width(font, word) * size > width:
            raise ValueError(f"Word exceeds {width:g} pts: {word}")
        joined = f"{remaining} {word}".lstrip()
        if remaining and unit_width(font, joined) * size > width:
            lines.append(remaining)
            remaining = word
        else:
            remaining = joined
    return (*lines, remaining) if remaining else tuple(lines)


class Page:
    def __init__(self, pdf_page: pymupdf.Page | None, style: Style, size: float, spacing: float):
        self.page = pdf_page
        self.style = style
        self.size = size
        self.spacing = spacing
        self.bottom = 0.0

    def fill(self, x: float, y: float, w: float, h: float, shade: str):
        if self.page is not None:
            self.page.draw_rect((x, y, x + w, y + h), color=None, fill=rgb(shade))

    def rule(self, x: float, y: float, width: float, color: str, weight: float = 1):
        if self.page is not None:
            self.page.draw_line((x, y), (x + width, y), color=rgb(color), width=weight)

    def text(
        self,
        x: float,
        y: float,
        width: float,
        text: str,
        *,
        size: float | None = None,
        font: str = "normal",
        color: str = INK,
        align: str = "left",
        leading: float = 1.39,
    ) -> float:
        size = size or self.size
        face = FONTS[font]
        for line in wrap(text, size, width, font):
            line_width = unit_width(font, line) * size
            line_x = {"left": x, "center": x + (width - line_width) / 2, "right": x + width - line_width}[
                align
            ]
            if self.page is not None:
                writer = pymupdf.TextWriter(self.page.rect)
                writer.append((line_x, y), line, font=face, fontsize=size)
                writer.write_text(self.page, color=rgb(color))
            self.bottom = max(self.bottom, y + size * 0.28)
            y += size * leading
        return y

    def section(self, x: float, y: float, width: float, text: str, *, ruled: bool = False) -> float:
        if ruled:
            self.rule(x, y - 17, width, self.style.accent, 0.6)
        return self.text(x, y, width, text.upper(), size=10, font="bold", color=self.style.accent) + 6

    def header(
        self, cv: Resume, y: float, *, centered: bool = False, divided: bool = False, classic: bool = False
    ) -> float:
        x = self.style.margin
        w = W - 2 * x
        alignment = "center" if centered else "left"
        # Times has the classic look for headings with Latin coverage; the embedded Noto face covers Vietnamese.
        font = "classic" if classic and all(FONTS["classic"].has_glyph(ord(c)) for c in cv.name) else "bold"
        y = self.text(
            x,
            y,
            w - (174 if divided else 0),
            cv.name,
            size=28 if divided else 32,
            font=font,
            color=self.style.accent,
            align=alignment,
            leading=1.0,
        )
        y = self.text(x, y, w - (174 if divided else 0), cv.title, size=13, color=INK, align=alignment)
        if divided:
            self.text(W - x - 162, y - 32, 162, cv.email, size=9.5, color=MUTED, align="right")
            self.text(W - x - 162, y - 17, 162, cv.city, size=9.5, color=MUTED, align="right")
        else:
            self.text(x, y + 4, w, f"{cv.email}  ·  {cv.city}", size=10, color=MUTED, align=alignment)
        return y + 33

    def profile(self, cv: Resume, x: float, y: float, width: float, *, heading: bool = True) -> float:
        if heading:
            y = self.section(x, y, width, cv.headings[0])
        return self.text(x, y, width, cv.profile) + 17 + self.spacing

    def experience(
        self,
        cv: Resume,
        x: float,
        y: float,
        width: float,
        *,
        dates: bool = False,
        timeline: bool = False,
        compact: bool = False,
        numbered: bool = False,
        ruled: bool = False,
    ) -> float:
        y = self.section(x, y, width, cv.headings[1], ruled=ruled)
        for index, role in enumerate(cv.roles):
            start = y
            inset = 111 if dates else 17 if timeline else 0
            inner = x + inset
            column = width - inset
            label = f"{role.title}  ·  {role.company}"
            if timeline and self.page is not None:
                self.page.draw_circle((x + 3, y - 3), 2.6, color=None, fill=rgb(self.style.accent))
            if dates:
                size = self.size + 0.2
                spaces = max(
                    2, int((inset / size - unit_width("bold", role.dates)) / unit_width("bold", " "))
                )
                dated = role.dates + "\u00a0" * spaces + label
                size = min(size, (width - 1) / unit_width("bold", dated))
                y = self.text(x, y, width, dated, size=size, font="bold")
            elif compact:
                label = f"{role.title}  ·  {role.dates}"
                label_size = min(self.size + 0.2, (column - 1) / unit_width("bold", label))
                y = self.text(inner, y, column, label, size=label_size, font="bold")
                y = self.text(inner, y, column, role.company, size=10.2, color=MUTED)
            else:
                y = self.text(inner, y, column, label, size=self.size + 0.5, font="bold")
                if not dates:
                    y = self.text(inner, y, column, role.dates, size=9.6, color=MUTED)
            y += 4
            for bullet in role.bullets:
                dot = "•" if not numbered else "–"
                self.text(inner, y, 10, dot, size=self.size - 0.3, color=self.style.accent)
                y = self.text(inner + 13, y, column - 13, bullet) + 3 + self.spacing / 2
            if timeline and self.page is not None:
                self.page.draw_line((x + 3, start + 4), (x + 3, y - 8), color=rgb(self.style.tint), width=2)
            y += (15 if index == 0 else 9) + self.spacing
        return y

    def project(self, cv: Resume, x: float, y: float, w: float, *, ruled: bool = False) -> float:
        if cv.project is None:
            return y
        y = self.section(x, y, w, PROJECT_TITLES[cv.locale], ruled=ruled)
        y = self.text(x, y, w, cv.project[0], size=self.size + 0.1, font="bold")
        return self.text(x, y, w, cv.project[1]) + 15 + self.spacing

    def skills(self, cv: Resume, x: float, y: float, w: float, *, stack: bool = False) -> float:
        y = self.section(x, y, w, cv.headings[2])
        size = min(self.size, 11)
        if stack:
            for item in cv.skillset:
                y = self.text(x, y, w, item, size=size, font="bold") + 1
        else:
            y = self.text(x, y, w, " · ".join(cv.skillset), size=size, font="bold")
        y += 15 + self.spacing / 2
        y = self.section(x, y, w, cv.headings[5])
        return self.text(x, y, w, cv.practices, size=size) + 17 + self.spacing

    def credentials(self, cv: Resume, x: float, y: float, w: float) -> float:
        y = self.section(x, y, w, cv.headings[3])
        size = min(self.size, 11)
        y = self.text(x, y, w, cv.degree, size=size, font="bold")
        y = self.text(x, y, w, cv.school, size=size)
        y = self.text(x, y, w, cv.graduation, size=9.5, color=MUTED) + 15 + self.spacing / 2
        y = self.section(x, y, w, cv.headings[4])
        for text in cv.languages:
            y = self.text(x, y, w, text, size=size) + 1
        return y


def classic(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    p.rule(left, 42, width, p.style.accent, 2.1)
    y = p.header(cv, 88, classic=True)
    y = p.profile(cv, left, y + 9, width)
    y = p.experience(cv, left, y + 9, width, ruled=True)
    y = p.project(cv, left, y + 7, width, ruled=True)
    p.rule(left, y - 3, width, p.style.accent, 0.6)
    half = (width - 32) / 2
    p.credentials(cv, left, y + 20, half)
    p.skills(cv, left + half + 32, y + 20, half)


def field_notes(p: Page, cv: Resume):
    left, panel = p.style.margin, 172
    p.fill(0, 0, 8, H, p.style.accent)
    p.fill(23, 173, panel, H - 207, p.style.tint)
    p.header(cv, 82)
    right = panel + left + 4
    width = W - left - right
    y = p.profile(cv, right, 201, width)
    y = p.experience(cv, right, y + 5, width, timeline=True, compact=True)
    p.project(cv, right, y + 4, width)
    y = p.skills(cv, left, 201, panel - 42, stack=True)
    p.credentials(cv, left, y + 9, panel - 42)


def atelier(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    p.fill(0, 0, 6, H, p.style.accent)
    p.header(cv, 86, divided=True)
    p.rule(left, 135, width, p.style.accent, 1.2)
    p.section(left, 166, 102, cv.headings[0])
    y = p.profile(cv, left + 122, 165, width - 122, heading=False)
    y = p.experience(cv, left, y + 10, width, ruled=True)
    p.fill(left - 13, y - 18, width + 26, H - y - 20, p.style.tint)
    middle = left + 263
    project_end = p.project(cv, left, y + 4, 235)
    p.skills(cv, left, project_end + 6, 235)
    p.credentials(cv, middle, y + 4, W - middle - left)


def modern_band(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    p.fill(0, 0, W, 152, p.style.tint)
    p.fill(0, 151, W, 4, p.style.accent)
    p.header(cv, 79)
    y = p.profile(cv, left, 190, width)
    y = p.experience(cv, left, y + 4, width, timeline=True)
    y = p.project(cv, left + 17, y, width - 17)
    p.rule(left, y + 3, width, p.style.accent, 1)
    p.credentials(cv, left + 235, y + 24, width - 235)
    p.skills(cv, left, y + 24, 206)


def ledger(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    p.fill(27, 31, W - 54, H - 62, "#FFFFFF")
    if p.page is not None:
        p.page.draw_rect((25, 24, W - 25, H - 24), color=rgb(p.style.accent), width=0.65)
    y = p.header(cv, 80, divided=True)
    y = p.profile(cv, left, y + 6, width, heading=False)
    y = p.experience(cv, left, y + 11, width, dates=True, numbered=True, ruled=True)
    p.rule(left, y + 2, width, p.style.accent, 0.65)
    cut = left + 192
    note_end = p.project(cv, cut, y + 22, W - cut - left)
    p.credentials(cv, cut, note_end + 4, W - cut - left)
    p.skills(cv, left, y + 22, 165, stack=True)


def portfolio(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    right = 387
    p.fill(right - 15, 163, W - right - 16, H - 201, p.style.tint)
    p.header(cv, 82)
    p.rule(left, 151, width, p.style.accent, 1.3)
    y = p.profile(cv, left, 191, right - left - 38)
    y = p.experience(cv, left, y + 4, right - left - 38, numbered=True, compact=True)
    p.project(cv, left, y + 1, right - left - 38)
    y = p.credentials(cv, right, 191, W - right - 53)
    p.skills(cv, right, y + 14, W - right - 53, stack=True)


def correspondence(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    p.rule(W / 2 - 22, 42, 44, p.style.accent, 2.2)
    p.header(cv, 87, centered=True, classic=True)
    y = p.profile(cv, left + 28, 174, width - 56, heading=False)
    y = p.experience(cv, left, y + 7, width, ruled=True)
    y = p.project(cv, left, y + 2, width, ruled=True)
    p.fill(left - 13, y - 6, width + 26, H - y - 34, p.style.tint)
    p.skills(cv, left + 2, y + 14, 192)
    p.credentials(cv, left + 225, y + 14, width - 225)


def split_header(p: Page, cv: Resume):
    left, width = p.style.margin, W - 2 * p.style.margin
    p.fill(0, 0, W, 130, p.style.tint)
    p.header(cv, 72, divided=True)
    p.rule(left, 133, width, p.style.accent, 1.5)
    p.section(left, 163, 99, cv.headings[0])
    y = p.profile(cv, left + 131, 163, width - 131, heading=False)
    y = p.experience(cv, left, y + 9, width, numbered=True, ruled=True)
    p.rule(left, y, width, p.style.accent, 0.9)
    half = (width - 29) / 2
    detail = p.project(cv, left, y + 22, half)
    p.skills(cv, left, detail + 5, half)
    p.credentials(cv, left + half + 29, y + 22, half)


LAYOUTS = (classic, field_notes, atelier, modern_band, ledger, portfolio, correspondence, split_header)


def render_pdf(cv: Resume, path: Path):
    style = STYLES[cv.template]
    layout = LAYOUTS[cv.template]
    # Keep 40 pt of bottom breathing room and scale spacing for the amount of copy on each page.
    fits = []
    for size in (12.4, 12.0, 11.7, 11.4, 11.1, 10.8, 10.5, 10.2):
        for spacing in range(1, 38, 2):
            sketch = Page(None, style, size, spacing)
            layout(sketch, cv)
            if 715 <= sketch.bottom <= H - 43:
                fits.append((size, -abs(sketch.bottom - 770), spacing))
    if not fits:
        raise ValueError(f"{cv.id}/{style.name}: could not fit the full résumé legibly on one page")
    size, _, spacing = max(fits)
    with pymupdf.open() as pdf:
        canvas = Page(pdf.new_page(width=W, height=H), style, size, spacing)
        layout(canvas, cv)
        pdf.set_metadata(
            {
                "title": f"{cv.name} — {cv.title}",
                "author": cv.name,
                "subject": "Fictional résumé for a recruiting demo",
                "creationDate": "D:20261217000000+00'00'",
                "modDate": "D:20261217000000+00'00'",
            }
        )
        pdf.subset_fonts()
        pdf.save(path, garbage=4, deflate=True, deflate_fonts=True, no_new_id=True)
