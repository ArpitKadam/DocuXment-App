"""The downloader against a pretend file host and a real temporary folder."""

import hashlib
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from app.ingestion.adams import Document
from app.ingestion.download import TooManyFailures, download_all, load_manifest

PDF = b"%PDF-1.7\nwritten for this test\n%%EOF\n"


def document(number: int) -> Document:
    accession = f"ML24001A{number:03d}"
    return Document(
        accession_number=accession,
        url=f"https://www.nrc.gov/docs/ML2400/{accession}.pdf",
    )


class Host:
    """Serves PDF for every request unless told otherwise."""

    def __init__(self) -> None:
        self.requested: list[str] = []
        self.broken: dict[str, int] = {}

    def client(self) -> httpx.Client:
        def handler(request: httpx.Request) -> httpx.Response:
            name = request.url.path.rsplit("/", 1)[1]
            self.requested.append(name)
            return httpx.Response(self.broken.get(name, 200), content=PDF)

        return httpx.Client(transport=httpx.MockTransport(handler))


def run(host: Host, folder: Path, documents: list[Document]) -> tuple[int, int, int]:
    summary = download_all(documents, host.client(), folder, sleep=lambda _: None)
    return summary.downloaded, summary.skipped, summary.failed


def test_saves_the_file_and_records_its_hash(tmp_path: Path) -> None:
    assert run(Host(), tmp_path, [document(1)]) == (1, 0, 0)

    entry = load_manifest(tmp_path)["ML24001A001"]
    assert (tmp_path / "pdfs" / "ML24001A001.pdf").read_bytes() == PDF
    assert entry.sha256 == hashlib.sha256(PDF).hexdigest()
    assert entry.size == len(PDF)
    assert entry.error is None


def test_second_run_downloads_nothing(tmp_path: Path) -> None:
    host = Host()
    run(host, tmp_path, [document(1), document(2)])
    host.requested.clear()

    assert run(host, tmp_path, [document(1), document(2)]) == (0, 2, 0)
    assert host.requested == []


def test_damaged_file_is_downloaded_again(tmp_path: Path) -> None:
    run(Host(), tmp_path, [document(1)])
    (tmp_path / "pdfs" / "ML24001A001.pdf").write_bytes(b"%PDF")

    assert run(Host(), tmp_path, [document(1)]) == (1, 0, 0)
    assert (tmp_path / "pdfs" / "ML24001A001.pdf").read_bytes() == PDF


class CutOff(httpx.SyncByteStream):
    def __init__(self, error: BaseException) -> None:
        self.error = error

    def __iter__(self) -> Iterator[bytes]:
        yield PDF[:8]
        raise self.error


@pytest.mark.parametrize("error", [httpx.ReadError("dropped"), KeyboardInterrupt()])
def test_cut_off_file_leaves_nothing_behind(tmp_path: Path, error: BaseException) -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=CutOff(error)))
    )

    if isinstance(error, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            download_all([document(1)], client, tmp_path, sleep=lambda _: None)
    else:
        download_all([document(1)], client, tmp_path, sleep=lambda _: None)

    assert list((tmp_path / "pdfs").iterdir()) == []


def test_run_stopped_halfway_continues_where_it_was(tmp_path: Path) -> None:
    host = Host()
    waits = 0

    def stop_after_first(_: float) -> None:
        nonlocal waits
        waits += 1
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        download_all([document(1), document(2)], host.client(), tmp_path, sleep=stop_after_first)
    host.requested.clear()

    assert run(host, tmp_path, [document(1), document(2)]) == (1, 1, 0)
    assert host.requested == ["ML24001A002.pdf"]


def test_file_saved_but_not_recorded_is_not_fetched_again(tmp_path: Path) -> None:
    run(Host(), tmp_path, [document(1)])
    (tmp_path / "manifest.json").unlink()
    host = Host()

    assert run(host, tmp_path, [document(1)]) == (0, 1, 0)
    assert host.requested == []
    assert load_manifest(tmp_path)["ML24001A001"].sha256 == hashlib.sha256(PDF).hexdigest()


def test_failure_is_recorded_and_tried_again_later(tmp_path: Path) -> None:
    host = Host()
    host.broken = {"ML24001A001.pdf": 404}

    assert run(host, tmp_path, [document(1), document(2)]) == (1, 0, 1)
    assert load_manifest(tmp_path)["ML24001A001"].error == "HTTP 404"

    host.broken = {}
    assert run(host, tmp_path, [document(1), document(2)]) == (1, 1, 0)
    assert load_manifest(tmp_path)["ML24001A001"].error is None


def test_stops_after_five_failures_in_a_row(tmp_path: Path) -> None:
    host = Host()
    host.broken = {f"ML24001A{n:03d}.pdf": 403 for n in range(1, 10)}

    with pytest.raises(TooManyFailures):
        run(host, tmp_path, [document(n) for n in range(1, 10)])

    assert len(host.requested) == 5
