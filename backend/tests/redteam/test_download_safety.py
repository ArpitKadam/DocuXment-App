"""What comes back from the search service is not trusted."""

import logging
from datetime import date
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.ingestion import download
from app.ingestion.adams import AdamsSearch, Document

PDF = b"%PDF-1.7\nx\n"
GOOD_URL = "https://www.nrc.gov/docs/ML2400/ML24001A001.pdf"


def fetch(folder: Path, url: str, response: httpx.Response) -> tuple[list[str], str | None]:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return response

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    document = Document(accession_number="ML24001A001", url=url)
    download.download_all([document], client, folder, sleep=lambda _: None)
    return requested, download.load_manifest(folder)["ML24001A001"].error


@pytest.mark.parametrize(
    "url",
    [
        "http://www.nrc.gov/docs/a.pdf",
        "https://evil.example/docs/a.pdf",
        "https://www.nrc.gov.evil.example/docs/a.pdf",
        "https://www.nrc.gov@evil.example/docs/a.pdf",
        "https://user:pw@www.nrc.gov/docs/a.pdf",
        "https://www.nrc.gov:8443/docs/a.pdf",
        "https://127.0.0.1/docs/a.pdf",
        "https://www.nrc.gov/admin/a.pdf",
        "https://www.nrc.gov/docs/../admin/a.pdf",
        "file:///etc/passwd",
        "",
    ],
)
def test_hostile_url_is_never_requested(tmp_path: Path, url: str) -> None:
    requested, error = fetch(tmp_path, url, httpx.Response(200, content=PDF))

    assert requested == []
    assert error == "address not allowed"


@pytest.mark.parametrize("accession", ["../../etc/passwd", "ML24001A001/..", "ML1", "x" * 11])
def test_accession_number_cannot_name_another_path(accession: str) -> None:
    with pytest.raises(ValidationError):
        Document(accession_number=accession, url=GOOD_URL)


def test_redirect_is_not_followed(tmp_path: Path) -> None:
    redirect = httpx.Response(301, headers={"location": "http://169.254.169.254/latest"})

    requested, error = fetch(tmp_path, GOOD_URL, redirect)

    assert requested == [GOOD_URL]
    assert error == "HTTP 301"


def test_page_that_is_not_a_pdf_is_rejected(tmp_path: Path) -> None:
    _, error = fetch(tmp_path, GOOD_URL, httpx.Response(200, content=b"<html>blocked</html>"))

    assert error == "not a PDF"
    assert list((tmp_path / "pdfs").iterdir()) == []


def test_oversized_file_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(download, "MAX_BYTES", 8)

    _, error = fetch(tmp_path, GOOD_URL, httpx.Response(200, content=PDF))

    assert error == "file too large"
    assert list((tmp_path / "pdfs").iterdir()) == []


def test_key_goes_to_the_search_service_only(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen[request.url.host] = request.headers.get("Ocp-Apim-Subscription-Key")
        if request.method == "POST":
            hit = {"AccessionNumber": "ML24001A001", "DocumentType": ["Letter"], "Url": GOOD_URL}
            return httpx.Response(200, json={"results": [{"document": hit}]})
        return httpx.Response(200, content=PDF)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    search = AdamsSearch(client, SecretStr("test-only-secret-key"), sleep=lambda _: None)
    with caplog.at_level(logging.DEBUG):
        found = search.find("Letter", date(2024, 1, 1), date(2024, 1, 2), 1)
        download.download_all(found, client, tmp_path, sleep=lambda _: None)

    assert seen == {"adams-api.nrc.gov": "test-only-secret-key", "www.nrc.gov": None}
    assert "test-only-secret-key" not in caplog.text
    assert "test-only-secret-key" not in (tmp_path / "manifest.json").read_text(encoding="utf-8")


def test_unencodable_characters_in_a_search_result_are_replaced(tmp_path: Path) -> None:
    document = Document.model_validate(
        {
            "AccessionNumber": "ML24001A001",
            "DocumentTitle": "a\ud800b",
            "DocketNumber": ["\udfff"],
            "Url": GOOD_URL,
        }
    )
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=PDF)))

    download.download_all([document], client, tmp_path, sleep=lambda _: None)

    entry = download.load_manifest(tmp_path)["ML24001A001"]
    assert (entry.title, entry.docket_numbers) == ("a?b", ["?"])
