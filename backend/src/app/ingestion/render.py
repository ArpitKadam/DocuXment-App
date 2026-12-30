"""Page images, used to show citations and by the heavier parsers."""

from math import sqrt
from pathlib import Path

import pypdfium2 as pdfium

DPI = 150
# A file can declare a page metres wide; this bounds the memory one image takes.
MAX_PIXELS = 25_000_000


def render_page(page: pdfium.PdfPage, target: Path) -> None:
    width, height = page.get_size()
    scale = min(DPI / 72, 0.999 * sqrt(MAX_PIXELS / max(width * height, 1)))
    part = target.with_name(target.name + ".part")
    page.render(scale=scale).to_pil().save(part, format="PNG")
    part.replace(target)
