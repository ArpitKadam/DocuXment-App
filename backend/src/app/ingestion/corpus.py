"""Download the approved corpus: `uv run python -m app.ingestion.corpus`.

Safe to stop and run again: finished files are not fetched twice, failed ones are retried.
"""

import json
import logging
from collections import Counter
from datetime import date

import httpx

from app.core.settings import AdamsSettings
from app.ingestion.adams import AdamsSearch, Document
from app.ingestion.download import download_all, load_manifest
from app.ingestion.pilot import AMENDMENT, EVENT_REPORT, INSPECTION

logger = logging.getLogger(__name__)

# Approved by the owner on 2026-12-31: docs/evaluation/pilot-report.md
START, END = date(2019, 1, 1), date(2025, 12, 31)
SITES = {
    "Arkansas Nuclear One": ["05000313", "05000368"],
    "Brunswick": ["05000324", "05000325"],
    "Columbia": ["05000397"],
    "Davis-Besse": ["05000346"],
    "Diablo Canyon": ["05000275", "05000323"],
    "LaSalle": ["05000373", "05000374"],
    "Palo Verde": ["05000528", "05000529", "05000530"],
    "South Texas": ["05000498", "05000499"],
    "Vogtle": ["05000424", "05000425", "05200025", "05200026"],
    "Watts Bar": ["05000390", "05000391"],
}
SITE_TYPES = [INSPECTION, EVENT_REPORT, AMENDMENT, "Safety Evaluation"]
GUIDANCE_TYPES = ["NRC Information Notice", "NRC Regulatory Issue Summary", "Regulatory Guide"]
# About 150 older documents, for their layouts: a few of each type for every site.
OLD_TYPES = [INSPECTION, EVENT_REPORT, AMENDMENT]
OLD_PER_TYPE = 5
MAX_PAGES = 100  # 10,000 results a query; reaching it is reported
# Research reports, added because charts are rare in the rest of the corpus.
REPORT_TYPE = "NUREG"
REPORT_SERIES = ("NUREG/CR", "NUREG/IA")
REPORT_COUNT = 40
REPORT_PAGES = range(30, 151)


def pick_reports(found: list[Document], count: int = REPORT_COUNT) -> list[Document]:
    """An even spread over `found`, which is in date order."""
    fitting = [
        document
        for document in found
        if any(series in document.title for series in REPORT_SERIES)
        and document.estimated_pages in REPORT_PAGES
    ]
    if len(fitting) <= count:
        return fitting
    return [fitting[i * len(fitting) // count] for i in range(count)]


def collect(search: AdamsSearch) -> dict[str, Document]:
    """Every document to download, once each, even if several dockets list it."""
    documents: dict[str, Document] = {}

    def add(document_type: str, start: date, end: date, limit: int, docket: str | None) -> None:
        found = search.find(document_type, start, end, limit, docket, max_pages=MAX_PAGES)
        if len(found) >= MAX_PAGES * 100:
            logger.warning("%s %s: results cut short", document_type, docket)
        logger.info("%s %s %s: %d", document_type, start.year, docket or "", len(found))
        documents.update({d.accession_number: d for d in found})

    for dockets in SITES.values():
        for document_type in SITE_TYPES:
            for docket in dockets:
                add(document_type, START, END, 10_000, docket)
        for document_type in OLD_TYPES:
            add(document_type, date(2000, 1, 1), date(2000, 12, 31), OLD_PER_TYPE, dockets[0])
    for document_type in GUIDANCE_TYPES:
        add(document_type, START, END, 10_000, None)
    reports = search.find(REPORT_TYPE, START, END, 10_000, max_pages=MAX_PAGES)
    chosen = pick_reports(reports)
    logger.info("%s: %d of %d chosen", REPORT_TYPE, len(chosen), len(reports))
    documents.update({d.accession_number: d for d in chosen})
    return documents


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = AdamsSettings()
    headers = {"User-Agent": "docuxment-research-downloader"}

    with httpx.Client(timeout=60, headers=headers) as client:
        search = AdamsSearch(client, settings.adams_primary_key, delay=0.5)
        documents = collect(search)
        logger.info("%d documents to have", len(documents))
        summary = download_all(documents.values(), client, settings.data_dir)

    manifest = load_manifest(settings.data_dir)
    listed = [manifest[number] for number in documents]
    record = {
        "listed": len(listed),
        "have": sum(entry.sha256 is not None for entry in listed),
        "missing_by_reason": dict(Counter(entry.error for entry in listed if entry.error)),
        "from_2000": sum((entry.document_date or "").startswith("2000") for entry in listed),
        "gigabytes": round(sum(entry.size or 0 for entry in listed) / 1e9, 2),
    }
    logger.info(
        "%d downloaded, %d already there, %d failed",
        summary.downloaded,
        summary.skipped,
        summary.failed,
    )
    print(json.dumps(record))


if __name__ == "__main__":
    main()
