"""Status checks and retries shared by every outside API."""

from collections.abc import Callable

import httpx

TRANSIENT_STATUSES = {408, 429, 500, 502, 503, 504}
ATTEMPTS = 4
LONGEST_WAIT = 120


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
