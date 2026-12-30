"""A downloaded file is untrusted: it must not crash the run or exhaust the machine."""

from pathlib import Path

import pytest
from pdf_factory import REPORT, PageSpec, make_pdf, text
from PIL import Image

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
