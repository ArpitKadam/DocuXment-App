"""Whether a page's text layer can be used."""

from typing import Any, Literal

from app.core.document import Signals

MIN_CHARACTERS = 20
MAX_GARBLED = 0.05
# Above either of these, a page without text has something on it that needs OCR.
PICTURE_AREA = 0.02
MANY_DRAWINGS = 50


def measure(page: Any) -> Signals:
    """Facts about a pdfplumber page."""
    glyphs = [char["text"] for char in page.chars if not char["text"].isspace()]
    unmapped = sum(glyph.startswith("(cid:") or glyph == "�" for glyph in glyphs)
    left, top, right, bottom = page.cropbox
    covered = sum(
        max(0, min(image["x1"], right) - max(image["x0"], left))
        * max(0, min(image["bottom"], bottom) - max(image["top"], top))
        for image in page.images
    )
    area = (right - left) * (bottom - top)
    return Signals(
        characters=len(glyphs),
        image_coverage=round(min(1.0, covered / area), 3) if area else 0,
        garbled=round(unmapped / len(glyphs), 3) if glyphs else 0,
        drawings=len(page.lines) + len(page.rects) + len(page.curves),
    )


def judge(signals: Signals) -> tuple[Literal["ok", "blank", "unreadable"], str]:
    if signals.characters < MIN_CHARACTERS:
        if signals.image_coverage > PICTURE_AREA or signals.drawings > MANY_DRAWINGS:
            return "unreadable", "no text layer"
        return ("ok" if signals.characters else "blank"), ""
    if signals.garbled > MAX_GARBLED:
        return "unreadable", "garbled text layer"
    return "ok", ""
