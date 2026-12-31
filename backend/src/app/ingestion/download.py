"""Download PDFs and keep a manifest of them.

A file gets its final name only when it is complete, so a stopped run leaves nothing
that looks finished.
"""

import hashlib
import logging
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import httpx
from pydantic import TypeAdapter

from app.ingestion.adams import Document, FetchError, check_status, retrying

logger = logging.getLogger(__name__)

PDF_HOST = "www.nrc.gov"
MAX_BYTES = 200 * 1024 * 1024
MAX_FAILURES_IN_A_ROW = 5


class TooManyFailures(RuntimeError):
    """The host is refusing us or is down; stop instead of hammering it."""


class Entry(Document):
    sha256: str | None = None
    size: int | None = None
    error: str | None = None


MANIFEST = TypeAdapter(dict[str, Entry])


@dataclass
class Summary:
    downloaded: int = 0
    skipped: int = 0
    failed: int = 0


def load_manifest(folder: Path) -> dict[str, Entry]:
    path = folder / "manifest.json"
    return MANIFEST.validate_json(path.read_bytes()) if path.is_file() else {}


def _save_manifest(folder: Path, manifest: dict[str, Entry]) -> None:
    temporary = folder / "manifest.json.part"
    temporary.write_bytes(MANIFEST.dump_json(manifest, indent=2))
    os.replace(temporary, folder / "manifest.json")


def is_allowed(url: str) -> bool:
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL:
        return False
    return (
        parsed.scheme == "https"
        and parsed.host == PDF_HOST
        and parsed.port is None
        and not parsed.userinfo
        and parsed.path.startswith("/docs/")
        and parsed.path.endswith(".pdf")
    )


def _download_pdf(
    client: httpx.Client, url: str, target: Path, sleep: Callable[[float], None]
) -> tuple[str, int]:
    part = target.with_name(target.name + ".part")

    def attempt() -> tuple[str, int]:
        digest = hashlib.sha256()
        size = 0
        head = b""
        with client.stream("GET", url, follow_redirects=False) as response:
            check_status(response)
            with part.open("wb") as file:
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise FetchError("file too large")
                    head += chunk[: 5 - len(head)]
                    digest.update(chunk)
                    file.write(chunk)
        if head != b"%PDF-":
            raise FetchError("not a PDF")
        part.replace(target)
        return digest.hexdigest(), size

    try:
        return retrying(attempt, sleep)
    finally:
        part.unlink(missing_ok=True)


def _hash_file(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download_all(
    documents: Iterable[Document],
    client: httpx.Client,
    folder: Path,
    sleep: Callable[[float], None] = time.sleep,
    delay: float = 1.0,
) -> Summary:
    pdfs = folder / "pdfs"
    pdfs.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(folder)
    summary = Summary()
    failures_in_a_row = 0

    for document in documents:
        key = document.accession_number
        target = pdfs / f"{key}.pdf"
        previous = manifest.get(key)
        entry = Entry.model_validate(document.model_dump())
        known = previous if previous and previous.sha256 else None

        if target.is_file() and (known is None or known.size == target.stat().st_size):
            if known:
                entry.sha256, entry.size = known.sha256, known.size
            else:
                entry.sha256, entry.size = _hash_file(target), target.stat().st_size
            summary.skipped += 1
            if entry != previous:
                manifest[key] = entry
                _save_manifest(folder, manifest)
            continue

        if not is_allowed(document.url):
            # A bad record, not a sign the host is in trouble: no count, no wait.
            entry.error = "address not allowed"
            summary.failed += 1
            logger.warning("%s not downloaded: %s", key, entry.error)
            manifest[key] = entry
            _save_manifest(folder, manifest)
            continue

        try:
            entry.sha256, entry.size = _download_pdf(client, document.url, target, sleep)
            summary.downloaded += 1
            failures_in_a_row = 0
        except FetchError as error:
            entry.error = str(error)
            summary.failed += 1
            failures_in_a_row += 1
            logger.warning("%s not downloaded: %s", key, error)

        manifest[key] = entry
        _save_manifest(folder, manifest)
        if failures_in_a_row >= MAX_FAILURES_IN_A_ROW:
            raise TooManyFailures(f"stopped after {failures_in_a_row} failures in a row")
        sleep(delay)

    return summary
