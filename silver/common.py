"""Shared helpers: PII masking and PII scan. Stdlib only."""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|\b(?:linkedin|github|gitlab|facebook|bitbucket|behance|fb)\.(?:com|me)\S*",
    re.I,
)
PHONEISH = re.compile(r"(?<![\w])\+?\d[\d\s().\-]{6,}\d(?![\w])")
DIGITRUN = re.compile(r"(?<!\d)\d{9,12}(?!\d)")
BIGDIGITS = re.compile(r"\d{9,}")
YEAR = re.compile(r"19[89]\d|20[0-3]\d")
HANDLE = re.compile(r"(?<![\w.])@[A-Za-z]\w{3,}")
DOMAIN = re.compile(r"\b[\w-]+\.(?:dev|io|me|net|org|com|vn)\b(?:/\S*)?", re.I)
MESSENGER = re.compile(r"\b(?:skype|telegram|zalo|tg)\s*[:\-]\s*\S+", re.I)
DOMAIN_OK = {"socket.io", "asp.net", "ado.net", "vb.net", "react.dev", "vite.dev", "svelte.dev", "angular.dev",
             "web.dev", "nuxt.dev", "bun.io", "mobx.dev"}
HANDLE_OK = {"@override", "@autowired", "@component", "@service", "@controller", "@restcontroller", "@entity",
             "@test", "@bean", "@injectable", "@input", "@output", "@transactional", "@configuration",
             "@repository", "@data", "@mock", "@mixin", "@media", "@import", "@keyframes", "@param", "@return"}


def _digits(s):
    return sum(c.isdigit() for c in s)


def _is_dateish(s):
    groups = re.findall(r"\d+", s)
    return all(len(g) <= 4 for g in groups) and any(YEAR.fullmatch(g) for g in groups)


def _domain_ok(m):
    return re.sub(r"/.*", "", m.group(0)).lower() in DOMAIN_OK


def _dom_sub(m):
    return m.group(0) if _domain_ok(m) else "[URL]"


def _hand_sub(m):
    return m.group(0) if m.group(0).lower() in HANDLE_OK else "[URL]"


def mask(text):
    text = EMAIL.sub("[EMAIL]", text)
    text = URL.sub("[URL]", text)
    text = MESSENGER.sub("[URL]", text)
    text = DOMAIN.sub(_dom_sub, text)
    text = HANDLE.sub(_hand_sub, text)

    def ph(m):
        s = m.group(0)
        if _digits(s) < 9 or _is_dateish(s):
            return s  # dates, year ranges, short numbers
        return "[ID]" if re.fullmatch(r"\d+", s) else "[PHONE]"

    text = PHONEISH.sub(ph, text)
    text = BIGDIGITS.sub("[ID]", text)
    return text


def pii_hits(text):
    """Return list of (kind, snippet) found in text. Empty means clean."""
    hits = []
    for m in EMAIL.finditer(text):
        hits.append(("email", m.group(0)[:20]))
    for rx, kind in ((URL, "url"), (MESSENGER, "messenger")):
        for m in rx.finditer(text):
            hits.append((kind, m.group(0)[:20]))
    for m in DOMAIN.finditer(text):
        if not _domain_ok(m):
            hits.append(("domain", m.group(0)[:20]))
    for m in HANDLE.finditer(text):
        if m.group(0).lower() not in HANDLE_OK:
            hits.append(("handle", m.group(0)[:20]))
    for m in PHONEISH.finditer(text):
        if _digits(m.group(0)) >= 9 and not _is_dateish(m.group(0)):
            hits.append(("phone", m.group(0)[:20]))
    for m in DIGITRUN.finditer(text):
        hits.append(("digits", m.group(0)[:20]))
    return hits
