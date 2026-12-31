"""A response shaped like the live API (made-up content) keeps giving the same fields.

The second result is malformed: it is skipped, and does not break the run.
"""

from datetime import date
from pathlib import Path

import httpx
from pydantic import SecretStr

from app.ingestion.adams import AdamsSearch

RESPONSE = (Path(__file__).parent / "snapshots" / "adams_response.json").read_bytes()


def test_saved_response_gives_the_same_manifest_fields() -> None:
    pages = [httpx.Response(200, content=RESPONSE), httpx.Response(200, json={"results": []})]
    client = httpx.Client(transport=httpx.MockTransport(lambda _: pages.pop(0)))
    search = AdamsSearch(client, SecretStr("test-only-adams-key"), sleep=lambda _: None)

    found = search.find("Inspection Report", date(2024, 1, 1), date(2024, 12, 31), 5)

    assert [document.model_dump() for document in found] == [
        {
            "accession_number": "ML24017A120",
            "title": "Example Station - Inspection Report 05000000/2023001",
            "document_date": "2024-01-18",
            "document_types": ["Inspection Report", "Letter"],
            "docket_numbers": ["05000000"],
            "report_numbers": ["IR 2023001"],
            "url": "https://www.nrc.gov/docs/ML2401/ML24017A120.pdf",
            "estimated_pages": None,
        }
    ]
