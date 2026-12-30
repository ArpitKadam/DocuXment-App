"""Download the small, varied pilot set: `uv run python -m app.ingestion.pilot`."""

import logging
from datetime import date

import httpx

from app.core.settings import AdamsSettings
from app.ingestion.adams import AdamsSearch
from app.ingestion.download import download_all

logger = logging.getLogger(__name__)

INSPECTION = "Inspection Report"
EVENT_REPORT = "Licensee Event Report (LER)"
AMENDMENT = "License-Operating (New/Renewal/Amendments) DKT 50"

# (document type, year, how many, docket). Several plants and years on purpose;
# the year 2000 entries bring in older layouts and scans.
PILOT: list[tuple[str, int, int, str | None]] = [
    (INSPECTION, 2019, 2, "05000373"),
    (INSPECTION, 2021, 2, "05000390"),
    (INSPECTION, 2023, 2, "05000424"),
    (INSPECTION, 2025, 2, "05000275"),
    (INSPECTION, 2000, 2, None),
    (EVENT_REPORT, 2020, 2, None),
    (EVENT_REPORT, 2022, 2, None),
    (EVENT_REPORT, 2024, 2, "05000373"),
    (EVENT_REPORT, 2000, 2, None),
    (AMENDMENT, 2021, 2, "05000424"),
    (AMENDMENT, 2023, 2, "05000390"),
    ("Safety Evaluation", 2022, 3, None),
    ("NRC Information Notice", 2020, 3, None),
    ("NRC Regulatory Issue Summary", 2019, 2, None),
    ("Regulatory Guide", 2021, 2, None),
]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = AdamsSettings()
    headers = {"User-Agent": "docuxment-research-downloader"}

    with httpx.Client(timeout=60, headers=headers) as client:
        search = AdamsSearch(client, settings.adams_primary_key)
        documents = {}
        for document_type, year, count, docket in PILOT:
            found = search.find(
                document_type, date(year, 1, 1), date(year, 12, 31), count, docket=docket
            )
            logger.info("%s %s %s: %d of %d", document_type, year, docket or "", len(found), count)
            documents.update({document.accession_number: document for document in found})

        summary = download_all(documents.values(), client, settings.data_dir)

    logger.info(
        "%d documents: %d downloaded, %d already there, %d failed",
        len(documents),
        summary.downloaded,
        summary.skipped,
        summary.failed,
    )


if __name__ == "__main__":
    main()
