import json
from datetime import date
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.ingestion.adams import AdamsSearch, Document, FetchError, TransientError, retrying


def result(number: int, types: list[str]) -> dict[str, Any]:
    accession = f"ML24001A{number:03d}"
    return {
        "document": {
            "AccessionNumber": accession,
            "DocumentTitle": f"Document {number}",
            "DocumentDate": "2024-01-01",
            "DocumentType": types,
            "DocketNumber": None,
            "DocumentReportNumber": None,
            "Url": f"https://www.nrc.gov/docs/ML2400/{accession}.pdf",
        }
    }


def search_over(pages: list[list[dict[str, Any]]], sent: list[dict[str, Any]]) -> AdamsSearch:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        page = pages.pop(0) if pages else []
        return httpx.Response(200, json={"count": 99, "results": page})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return AdamsSearch(client, SecretStr("test-only-adams-key"), sleep=lambda _: None)


def test_null_fields_become_empty() -> None:
    document = Document.model_validate({**result(1, [])["document"], "DocumentTitle": None})

    assert (document.title, document.docket_numbers, document.report_numbers) == ("", [], [])


def test_request_filters_by_type_dates_and_docket() -> None:
    sent: list[dict[str, Any]] = []

    search_over([], sent).find(
        "Inspection Report", date(2024, 1, 1), date(2024, 12, 31), 5, docket="05000373"
    )

    assert sent[0]["q"] == ""
    assert sent[0]["skip"] == 0
    assert sent[0]["filters"] == [
        {"field": "DocumentType", "operator": "equals", "value": "Inspection Report"},
        {
            "field": "DocumentDate",
            "value": "(DocumentDate ge '2024-01-01' and DocumentDate le '2024-12-31')",
        },
        {"field": "DocketNumber", "operator": "equals", "value": "05000373"},
    ]


def test_pages_until_enough_documents_of_the_exact_type() -> None:
    sent: list[dict[str, Any]] = []
    pages = [
        [result(1, ["Safety Evaluation Report"]), result(2, ["Safety Evaluation"])],
        [result(3, ["Safety Evaluation"]), result(4, ["Safety Evaluation"])],
    ]

    found = search_over(pages, sent).find(
        "Safety Evaluation", date(2024, 1, 1), date(2024, 2, 1), 2
    )

    assert [d.accession_number for d in found] == ["ML24001A002", "ML24001A003"]
    assert [body["skip"] for body in sent] == [0, 2]


def test_transient_errors_are_retried_and_retry_after_is_honoured() -> None:
    waits: list[float] = []
    outcomes: list[Exception | str] = [
        TransientError("HTTP 429", retry_after=30),
        httpx.ConnectError("down"),
        "done",
    ]

    def call() -> str:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    assert retrying(call, waits.append) == "done"
    assert waits == [30, 2]


def test_gives_up_after_four_attempts() -> None:
    attempts: list[int] = []

    def call() -> None:
        attempts.append(1)
        raise httpx.ReadTimeout("slow")

    with pytest.raises(FetchError, match="ReadTimeout"):
        retrying(call, lambda _: None)

    assert len(attempts) == 4


def test_permanent_errors_are_not_retried() -> None:
    attempts: list[int] = []

    def call() -> None:
        attempts.append(1)
        raise FetchError("HTTP 404")

    with pytest.raises(FetchError):
        retrying(call, lambda _: None)

    assert len(attempts) == 1


def test_reads_the_page_count_and_tolerates_junk() -> None:
    def pages(value: object) -> int | None:
        return Document.model_validate(
            {"AccessionNumber": "ML24001A001", "EstimatedPageCount": value}
        ).estimated_pages

    assert (pages(12), pages("7"), pages(None), pages("unknown"), pages(-1)) == (
        12,
        7,
        None,
        None,
        None,
    )
