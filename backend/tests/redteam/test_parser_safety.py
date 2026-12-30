"""A downloaded file is untrusted: it must not crash the run or exhaust the machine."""

from collections.abc import Iterator
from math import ceil
from pathlib import Path

import pytest
from pdf_factory import REPORT, PageSpec, make_pdf, text
from pdfminer.pdfpage import PDFPage
from PIL import Image

from app.core.document import ParsedDocument
from app.ingestion import parse, render


def test_enormous_page_does_not_make_an_enormous_image(tmp_path: Path) -> None:
    path = tmp_path / "ML24001A001.pdf"
    path.write_bytes(make_pdf(PageSpec(text(72, 72, "x"), media_box=(0, 0, 14400, 14400))))

    page = parse.parse_file(path, tmp_path).pages[0]

    width, height = Image.open(tmp_path / page.image).size
    assert width * height <= render.MAX_PIXELS


@pytest.mark.parametrize(
    "content",
    [b"", b"%PDF-1.7\nnot really", make_pdf(REPORT)[:200], b"\x00" * 4096],
    ids=["empty", "garbage", "truncated", "zeros"],
)
def test_broken_file_is_recorded_not_raised(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "ML24001A001.pdf"
    path.write_bytes(content)

    document = parse.parse_file(path, tmp_path)

    assert document.error
    assert document.pages == []


def test_document_with_too_many_pages_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(parse, "MAX_PAGES", 2)
    path = tmp_path / "ML24001A001.pdf"
    path.write_bytes(make_pdf(PageSpec(), PageSpec(), PageSpec()))

    document = parse.parse_file(path, tmp_path)

    assert document.error == "too many pages"
    assert not (tmp_path / "pages").exists()


def test_one_bad_document_does_not_stop_the_others(tmp_path: Path) -> None:
    (tmp_path / "pdfs").mkdir()
    (tmp_path / "pdfs" / "ML24001A001.pdf").write_bytes(b"%PDF-1.7\nbroken")
    (tmp_path / "pdfs" / "ML24001A002.pdf").write_bytes(make_pdf(REPORT))

    documents = parse.parse_folder(tmp_path)

    assert [(d.document_id, bool(d.error), len(d.pages)) for d in documents] == [
        ("ML24001A001", True, 0),
        ("ML24001A002", False, 1),
    ]


def test_unencodable_characters_do_not_stop_the_run(tmp_path: Path) -> None:
    (tmp_path / "pdfs").mkdir()
    # 25 copies of half a surrogate pair, which cannot be written as UTF-8.
    hostile = PageSpec(f"BT /F3 11 Tf 72 700 Td <{'D800' * 25}> Tj ET\n")
    (tmp_path / "pdfs" / "ML24001A001.pdf").write_bytes(make_pdf(hostile, identity_font=True))
    (tmp_path / "pdfs" / "ML24001A002.pdf").write_bytes(make_pdf(REPORT))

    documents = parse.parse_folder(tmp_path)

    assert [d.document_id for d in documents] == ["ML24001A001", "ML24001A002"]
    saved = sorted((tmp_path / "parsed" / "pdfplumber").glob("*.json"))
    assert len(saved) == 2
    for path in saved:
        ParsedDocument.model_validate_json(path.read_bytes())


def test_damaged_saved_result_is_parsed_again(tmp_path: Path) -> None:
    (tmp_path / "pdfs").mkdir()
    (tmp_path / "pdfs" / "ML24001A001.pdf").write_bytes(make_pdf(REPORT))
    parse.parse_folder(tmp_path)
    saved = tmp_path / "parsed" / "pdfplumber" / "ML24001A001.json"
    saved.write_bytes(saved.read_bytes()[:40])

    assert [d.document_id for d in parse.parse_folder(tmp_path)] == ["ML24001A001"]
    ParsedDocument.model_validate_json(saved.read_bytes())


def test_libraries_disagreeing_about_the_page_count_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One library could be shown three pages while the other is shown thousands.
    walked: list[int] = []

    def many_pages(document: object) -> Iterator[int]:
        for number in range(10_000_000):
            walked.append(number)
            yield number

    monkeypatch.setattr(PDFPage, "create_pages", many_pages)
    path = tmp_path / "ML24001A001.pdf"
    path.write_bytes(make_pdf(REPORT))

    document = parse.parse_file(path, tmp_path)

    assert (document.error, document.pages) == ("page counts disagree", [])
    assert len(walked) == parse.MAX_PAGES + 1


class SizedPage:
    """Stands in for a PDFium page, to reach sizes a test file cannot express."""

    def __init__(self, width: float, height: float) -> None:
        self.size = width, height
        self.pixels = 0

    def get_size(self) -> tuple[float, float]:
        return self.size

    def render(self, scale: float) -> "SizedPage":
        self.pixels = ceil(self.size[0] * scale) * ceil(self.size[1] * scale)
        return self

    def to_pil(self) -> Image.Image:
        return Image.new("RGB", (1, 1))


@pytest.mark.parametrize(
    ("width", "height"), [(0.001, 1e9), (1e9, 0.001), (1, 1e12), (14400, 14400), (612, 792)]
)
def test_image_stays_within_the_pixel_cap_for_any_shape(
    tmp_path: Path, width: float, height: float
) -> None:
    page = SizedPage(width, height)

    render.render_page(page, tmp_path / "page.png")

    assert 0 < page.pixels <= render.MAX_PIXELS


@pytest.mark.parametrize("width", [0.0, -1.0, float("inf"), float("nan")])
def test_impossible_page_size_is_not_rendered(tmp_path: Path, width: float) -> None:
    with pytest.raises(ValueError, match="page size"):
        render.render_page(SizedPage(width, 792), tmp_path / "page.png")
