"""Page images, used to show citations and by the heavier parsers."""

from math import ceil, inf, sqrt
from pathlib import Path

import pypdfium2 as pdfium

DPI = 150
# A file can declare a page metres wide; this bounds the memory one image takes.
MAX_PIXELS = 25_000_000
MAX_SIDE = 10_000


def render_page(page: pdfium.PdfPage, target: Path) -> None:
    width, height = page.get_size()
    if not (0 < width < inf and 0 < height < inf):
        raise ValueError("impossible page size")
    scale = min(
        DPI / 72, MAX_SIDE / max(width, height), 0.999 * sqrt(MAX_PIXELS / (width * height))
    )
    # Each side rounds up to at least one pixel, so check the size that will be made.
    if ceil(width * scale) * ceil(height * scale) > MAX_PIXELS:
        raise ValueError("page size too extreme to render")
    part = target.with_name(target.name + ".part")
    page.render(scale=scale).to_pil().save(part, format="PNG")
    part.replace(target)
