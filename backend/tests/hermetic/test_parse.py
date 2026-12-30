"""Parses PDFs written by the test, into a real temporary folder."""

from pathlib import Path

import pytest
from pdf_factory import REPORT, PageSpec, make_pdf, picture, text, upright_on_rotated_page
from PIL import Image, ImageDraw

from app.core.document import Block, ParsedDocument
from app.ingestion.parse import parse_file, parse_folder


def parse(folder: Path, *pages: PageSpec) -> ParsedDocument:
    path = folder / "ML24001A001.pdf"
    path.write_bytes(make_pdf(*pages))
    return parse_file(path, folder)


def test_finds_headings_text_tables_and_figures_in_reading_order(tmp_path: Path) -> None:
    page = parse(tmp_path, REPORT).pages[0]

    assert page.status == "ok"
    assert [block.type for block in page.blocks] == ["heading", "text", "table", "figure"]
    heading, body, table, _ = page.blocks
    assert heading.text == "Inspection Summary"
    assert body.text.count("\n") == 3
    assert table.rows == [["Finding", "Severity"], ["Valve", "Green"], ["Pump", "White"]]
    assert "Valve" not in body.text


def ink(image: Image.Image) -> int:
    return sum(image.convert("L").histogram()[:200])


def assert_boxes_match_image(folder: Path, document: ParsedDocument) -> None:
    page = document.pages[0]
    image = Image.open(folder / page.image).convert("L")
    outside = image.copy()
    draw = ImageDraw.Draw(outside)

    def pixels(block: Block) -> tuple[int, int, int, int]:
        left, top, right, bottom = block.bbox
        return (
            int(left * image.width) - 3,
            int(top * image.height) - 3,
            int(right * image.width) + 3,
            int(bottom * image.height) + 3,
        )

    for block in page.blocks:
        assert ink(image.crop(pixels(block))) > 20, f"nothing drawn under {block.type}"
        draw.rectangle(pixels(block), fill=255)

    assert ink(outside) == 0, "something drawn is not covered by any block"


@pytest.mark.parametrize(
    "page",
    [
        REPORT,
        PageSpec(text(172, 800, "Offset media box"), media_box=(100, 100, 712, 892)),
        PageSpec(text(150, 600, "Inside the crop box"), crop_box=(100, 150, 500, 700)),
        PageSpec(upright_on_rotated_page(100, 72, "Rotated landscape page"), rotate=90),
    ],
    ids=["report", "offset", "cropped", "rotated"],
)
def test_block_positions_line_up_with_the_page_image(tmp_path: Path, page: PageSpec) -> None:
    document = parse(tmp_path, page)

    assert document.pages[0].blocks
    assert_boxes_match_image(tmp_path, document)


def test_rotated_page_reads_in_order(tmp_path: Path) -> None:
    page = PageSpec(upright_on_rotated_page(100, 72, "Rotated landscape page"), rotate=90)

    assert parse(tmp_path, page).pages[0].blocks[0].text == "Rotated landscape page"


def test_scan_is_unreadable_and_empty_page_is_blank(tmp_path: Path) -> None:
    document = parse(tmp_path, PageSpec(picture(0, 0, 612, 792)), PageSpec())

    assert [(p.status, p.reason, p.blocks) for p in document.pages] == [
        ("unreadable", "no text layer", []),
        ("blank", "", []),
    ]
    assert all((tmp_path / p.image).is_file() for p in document.pages)


def test_second_run_skips_finished_documents(tmp_path: Path) -> None:
    (tmp_path / "pdfs").mkdir()
    (tmp_path / "pdfs" / "ML24001A001.pdf").write_bytes(make_pdf(REPORT))

    assert [d.document_id for d in parse_folder(tmp_path)] == ["ML24001A001"]
    assert parse_folder(tmp_path) == []

    (tmp_path / "pdfs" / "ML24001A001.pdf").write_bytes(make_pdf(REPORT, PageSpec()))
    assert len(parse_folder(tmp_path)[0].pages) == 2

    saved = (tmp_path / "parsed" / "pdfplumber" / "ML24001A001.json").read_bytes()
    assert len(ParsedDocument.model_validate_json(saved).pages) == 2
