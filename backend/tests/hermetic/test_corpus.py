"""The full corpus download against a stand-in for ADAMS."""

import json
from pathlib import Path

import httpx
from pydantic import SecretStr

from app.ingestion.adams import AdamsSearch, Document
from app.ingestion.corpus import collect
from app.ingestion.download import download_all, load_manifest


def number(index: int) -> str:
    return f"ML24001A{index:03d}"


def test_a_report_found_under_two_dockets_is_listed_once() -> None:
    asked: list[dict[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["skip"]:
            return httpx.Response(200, json={"results": []})
        filters = {f["field"]: f["value"] for f in body["filters"]}
        asked.append(filters)
        hit = {"AccessionNumber": number(1), "DocumentType": [filters["DocumentType"]]}
        return httpx.Response(200, json={"results": [{"document": hit}]})

    client = httpx.Client(transport=httpx.MockTransport(answer))
    search = AdamsSearch(client, SecretStr("test-only-adams-key"), sleep=lambda _: None)

    documents = collect(search)

    assert list(documents) == [number(1)]
    assert "05000325" in {filters.get("DocketNumber") for filters in asked}
    assert any("2000-01-01" in filters["DocumentDate"] for filters in asked)


def test_records_without_a_usable_address_do_not_stop_the_run(tmp_path: Path) -> None:
    unusable = [Document(accession_number=number(i)) for i in range(8)]
    good = Document(
        accession_number=number(9), url="https://www.nrc.gov/docs/ML2400/ML24001A009.pdf"
    )
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"%PDF-1.7"))
    )

    summary = download_all([*unusable, good], client, tmp_path, sleep=lambda _: None)

    assert (summary.failed, summary.downloaded) == (8, 1)
    assert load_manifest(tmp_path)[number(0)].error == "address not allowed"
