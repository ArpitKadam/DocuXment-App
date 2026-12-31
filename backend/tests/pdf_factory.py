"""Small PDFs built by the tests themselves, so no real document is committed."""

from dataclasses import dataclass

Box = tuple[float, float, float, float]


def text(x: float, y: float, value: str, size: int = 11, bold: bool = False) -> str:
    return f"BT /F{2 if bold else 1} {size} Tf {x} {y} Td ({value}) Tj ET\n"


def upright_on_rotated_page(x: float, y: float, value: str, size: int = 11) -> str:
    """Text that reads left to right on a page with /Rotate 90."""
    return f"BT /F1 {size} Tf 0 1 -1 0 {x} {y} Tm ({value}) Tj ET\n"


def line(x1: float, y1: float, x2: float, y2: float) -> str:
    return f"{x1} {y1} m {x2} {y2} l S\n"


def picture(x: float, y: float, width: float, height: float) -> str:
    return f"q {width} 0 0 {height} {x} {y} cm /Im1 Do Q\n"


@dataclass
class PageSpec:
    content: str = ""
    media_box: Box = (0, 0, 612, 792)
    crop_box: Box | None = None
    rotate: int = 0


def _stream(dictionary: str, data: bytes) -> bytes:
    return f"<< {dictionary} /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream"


def make_pdf(*pages: PageSpec, identity_font: bool = False) -> bytes:
    """`identity_font` adds a font F3 whose two-byte codes are read as Unicode numbers."""
    extra_font = 6 + 2 * len(pages)
    fonts = f" /F3 {extra_font} 0 R" if identity_font else ""
    kids = " ".join(f"{6 + 2 * index} 0 R" for index in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        _stream(
            "/Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray "
            "/BitsPerComponent 8",
            bytes([96, 96, 96, 96]),
        ),
    ]
    for index, page in enumerate(pages):
        boxes = "/MediaBox [{} {} {} {}]".format(*page.media_box)
        if page.crop_box:
            boxes += " /CropBox [{} {} {} {}]".format(*page.crop_box)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R {boxes} /Rotate {page.rotate} "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R{fonts} >> /XObject << /Im1 5 0 R >> >> "
            f"/Contents {7 + 2 * index} 0 R >>".encode()
        )
        objects.append(_stream("", page.content.encode("latin-1")))
    if identity_font:
        objects.append(
            b"<< /Type /Font /Subtype /Type0 /BaseFont /Helvetica /Encoding /Identity-H "
            b"/ToUnicode /Identity-H /DescendantFonts [<< /Type /Font /Subtype /CIDFontType2 "
            b"/BaseFont /Helvetica /DW 600 /CIDSystemInfo "
            b"<< /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> >>] >>"
        )

    output = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    table = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    output += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    output += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n".encode()
    )
    return bytes(output)


BODY = "".join(
    text(72, 640 - 14 * n, f"Inspectors reviewed the maintenance records, line {n}.")
    for n in range(4)
)
TABLE = (
    "".join(line(72, y, 372, y) for y in (480, 460, 440, 420))
    + "".join(line(x, 420, x, 480) for x in (72, 222, 372))
    + "".join(
        text(x, y, value)
        for y, row in (
            (466, ("Finding", "Severity")),
            (446, ("Valve", "Green")),
            (426, ("Pump", "White")),
        )
        for x, value in zip((78, 228), row, strict=True)
    )
)
REPORT = PageSpec(
    text(72, 700, "Inspection Summary", size=18, bold=True)
    + BODY
    + TABLE
    + picture(72, 200, 200, 150)
)
