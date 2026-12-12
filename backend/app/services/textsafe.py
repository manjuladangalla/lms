"""Make free-form text safe for reportlab's built-in PDF fonts.

Helvetica/Times use WinAnsi encoding, so characters such as ``ē``, ``ā``,
en-dashes or a stray U+FFFD render as a black box (``■``).  This helper
normalises the text to something those fonts can actually draw.
"""

import unicodedata

_MAP = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u2026": "...",
    "\u00a0": " ",
    "\u200b": "",
    "\u200c": "",
    "\u200d": "",
    "\u2022": "-",
    "\ufeff": "",
    "\ufffd": "",
}

# Extra glyphs that WinAnsiEncoding does contain (besides Latin-1).
_WINANSI_EXTRA = set("€‚ƒ„…†‡ˆ‰Š‹ŒŽ•–—˜™š›œžŸ")


def pdf_safe(text: str | None) -> str:
    """Return *text* with unsupported characters transliterated or removed."""
    s = unicodedata.normalize("NFKC", str(text or ""))
    for old, new in _MAP.items():
        s = s.replace(old, new)

    # Split accents/diacritics into base letter + combining mark, then drop the mark.
    s = unicodedata.normalize("NFKD", s)
    out: list[str] = []
    for ch in s:
        if unicodedata.combining(ch):
            continue
        code = ord(ch)
        if ch in "\n\r\t":
            out.append(" ")
        elif code < 32:
            continue
        elif code <= 0xFF or ch in _WINANSI_EXTRA:
            out.append(ch)
        elif unicodedata.category(ch).startswith("L"):
            # Non-Latin letter we cannot draw with the built-in fonts.
            out.append("?")
        # Remaining symbols/emoji are dropped rather than shown as boxes.
    return "".join(out)
