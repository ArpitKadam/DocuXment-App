"""Search the NRC's ADAMS library. See docs/superpowers/plans for how the live API behaves."""

import logging
import time
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any

import httpx
from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    BeforeValidator,
    Field,
    SecretStr,
    ValidationError,
)

from app.core.document import utf8_safe

logger = logging.getLogger(__name__)

SEARCH_URL = "https://adams-api.nrc.gov/aps/api/search"
KEY_HEADER = "Ocp-Apim-Subscription-Key"
TRANSIENT_STATUSES = {408, 429, 500, 502, 503, 504}
ATTEMPTS = 4
LONGEST_WAIT = 120
# Bounds a query whose matches are rare, at 100 results a page.
MAX_PAGES = 5


class FetchError(Exception):
    """A request that will not succeed if repeated now."""


class TransientError(Exception):
    def __init__(self, message: str, retry_after: float = 0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def check_status(response: httpx.Response) -> None:
    if response.status_code == 200:
        return
    message = f"HTTP {response.status_code}"
    if response.status_code in TRANSIENT_STATUSES:
        wait = response.headers.get("retry-after", "")
        raise TransientError(message, min(int(wait), LONGEST_WAIT) if wait.isdigit() else 0)
    raise FetchError(message)


def retrying[T](call: Callable[[], T], sleep: Callable[[float], None]) -> T:
    for attempt in range(ATTEMPTS):
        try:
            return call()
        except (httpx.RequestError, TransientError) as error:
            if attempt == ATTEMPTS - 1:
                reason = str(error) if isinstance(error, TransientError) else type(error).__name__
                raise FetchError(reason) from error
            wait = error.retry_after if isinstance(error, TransientError) else 0
            sleep(max(2**attempt, wait))
    raise AssertionError("unreachable")


def _as_list(value: Any) -> Any:
    if value is None:
        return []
    return [value] if isinstance(value, str) else value


def _as_text(value: Any) -> Any:
    return "" if value is None else value


Safe = Annotated[str, AfterValidator(utf8_safe)]
Text = Annotated[Safe, BeforeValidator(_as_text)]
Texts = Annotated[list[Safe], BeforeValidator(_as_list)]


def _field(api_name: str, name: str, **options: Any) -> Any:
    return Field(validation_alias=AliasChoices(api_name, name), **options)


class Document(BaseModel):
    """One ADAMS document. Accepts the API's field names and our own."""

    # The accession number becomes a file name, so its shape is enforced.
    accession_number: str = _field(
        "AccessionNumber", "accession_number", pattern=r"^ML[0-9]{5}[0-9A-Z][0-9]{3}$"
    )
    title: Text = _field("DocumentTitle", "title", default="")
    document_date: Safe | None = _field("DocumentDate", "document_date", default=None)
    document_types: Texts = _field("DocumentType", "document_types", default_factory=list)
    docket_numbers: Texts = _field("DocketNumber", "docket_numbers", default_factory=list)
    report_numbers: Texts = _field("DocumentReportNumber", "report_numbers", default_factory=list)
    url: Text = _field("Url", "url", default="")


class AdamsSearch:
    def __init__(
        self,
        client: httpx.Client,
        key: SecretStr,
        sleep: Callable[[float], None] = time.sleep,
        delay: float = 1.0,
    ) -> None:
        self._client = client
        self._key = key
        self._sleep = sleep
        self._delay = delay

    def find(
        self,
        document_type: str,
        start: date,
        end: date,
        limit: int,
        docket: str | None = None,
    ) -> list[Document]:
        """Up to `limit` documents of exactly this type, oldest first."""
        dates = f"(DocumentDate ge '{start.isoformat()}' and DocumentDate le '{end.isoformat()}')"
        filters = [
            {"field": "DocumentType", "operator": "equals", "value": document_type},
            {"field": "DocumentDate", "value": dates},
        ]
        if docket:
            filters.append({"field": "DocketNumber", "operator": "equals", "value": docket})

        found: list[Document] = []
        skip = 0
        for _ in range(MAX_PAGES):
            results = self._page(filters, skip)
            for result in results:
                try:
                    hit = result.get("document") if isinstance(result, dict) else None
                    document = Document.model_validate(hit)
                except ValidationError as error:
                    logger.warning("skipped a malformed result: %s", error.errors()[0]["loc"])
                    continue
                # The API's "equals" also matches longer type names, such as drafts.
                if document_type in document.document_types:
                    found.append(document)
                    if len(found) == limit:
                        return found
            if not results:
                break
            skip += len(results)
        return found

    def _page(self, filters: list[dict[str, str]], skip: int) -> list[Any]:
        body = {
            "q": "",
            "filters": filters,
            "anyFilters": [],
            "mainLibFilter": True,
            "legacyLibFilter": False,
            "sort": "DocumentDate",
            "sortDirection": 0,
            "skip": skip,
            "content": False,
        }

        def call() -> list[Any]:
            response = self._client.post(
                SEARCH_URL, json=body, headers={KEY_HEADER: self._key.get_secret_value()}
            )
            check_status(response)
            try:
                return list(response.json()["results"])
            except (ValueError, KeyError, TypeError) as error:
                raise FetchError("unexpected search response") from error

        results = retrying(call, self._sleep)
        self._sleep(self._delay)
        return results
