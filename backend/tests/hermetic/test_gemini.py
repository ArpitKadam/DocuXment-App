"""The Gemini client against a stand-in server and the test PostgreSQL.

Needs the test stack: docker compose -f infra/compose.test.yaml up -d --wait
"""

import json
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from pydantic import SecretStr

from app.agent.gemini import Gemini
from app.agent.spend import SpendCapReached, SpendLedger
from app.core.http import FetchError

CONNECTION = {
    "host": "127.0.0.1",
    "port": 55432,
    "user": "docuxment",
    "password": "test-only-password",
    "dbname": "docuxment",
}
KEY = SecretStr("test-only-gemini-key")


def sse(*events: dict[str, Any]) -> bytes:
    lines = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
    return (lines + "data: [DONE]\n\n").encode()


def completed(input_tokens: int = 1000, output_tokens: int = 100) -> dict[str, Any]:
    usage = {
        "total_input_tokens": input_tokens,
        "total_output_tokens": output_tokens,
        "total_thought_tokens": 100,
        "total_cached_tokens": 0,
    }
    return {
        "event_type": "interaction.completed",
        "interaction": {"status": "completed", "usage": usage},
    }


def text_answer(*parts: str) -> bytes:
    deltas = [
        {"event_type": "step.delta", "index": 0, "delta": {"type": "text", "text": part}}
        for part in parts
    ]
    start = {"event_type": "step.start", "index": 0, "step": {"type": "model_output"}}
    return sse(start, *deltas, completed())


class Server:
    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        response = self.responses.pop(0) if self.responses else ok()
        if isinstance(response, Exception):
            raise response
        return response


def ok(*parts: str) -> httpx.Response:
    return httpx.Response(200, content=text_answer(*(parts or ("Hello",))))


@pytest.fixture
def table() -> Iterator[str]:
    name = "gemini_calls_test"
    yield name
    with psycopg.connect(**CONNECTION) as connection:  # type: ignore[arg-type]
        connection.execute("DROP TABLE IF EXISTS gemini_calls_test")


def client(
    server: Callable[[httpx.Request], httpx.Response],
    table: str,
    cap: str = "1",
    cache: Path | None = None,
) -> Gemini:
    return Gemini(
        httpx.Client(transport=httpx.MockTransport(server)),
        KEY,
        SpendLedger(CONNECTION, Decimal(cap), table=table),
        model="test-model",
        cache_dir=cache,
        sleep=lambda _: None,
    )


def test_streams_text_and_records_what_it_cost(table: str) -> None:
    server = Server(ok("Hel", "lo"))
    heard: list[str] = []

    reply = client(server, table).generate("Hi", purpose="test", on_text=heard.append)

    assert (reply.text, heard, reply.status) == ("Hello", ["Hel", "lo"], "completed")
    # 1000 input at $0.30 and 100 output + 100 thought at $2.50 per million.
    assert reply.cost_usd == Decimal("0.0008")
    assert SpendLedger(CONNECTION, Decimal(1), table=table).spent() == Decimal("0.0008")
    sent = server.requests[0]
    assert sent["store"] is False
    assert sent["generation_config"]["thinking_level"] == "minimal"


def test_nothing_is_sent_once_the_cap_is_reached(table: str) -> None:
    server = Server()
    gemini = client(server, table, cap="0.004")

    with pytest.raises(SpendCapReached):
        for _ in range(100):
            gemini.generate("Hi", purpose="test", max_output_tokens=1000)
    sent = len(server.requests)

    with pytest.raises(SpendCapReached):
        gemini.generate("Hi", purpose="test", max_output_tokens=1000)
    assert len(server.requests) == sent > 0
    assert gemini.ledger.spent() <= Decimal("0.004")


def test_calls_at_the_same_time_cannot_pass_the_cap_together(table: str) -> None:
    ledger = SpendLedger(CONNECTION, Decimal("0.01"), table=table)

    def reserve(_: int) -> bool:
        try:
            ledger.reserve("test", Decimal("0.003"))
        except SpendCapReached:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(reserve, range(8))) == 3


def test_busy_server_is_retried_and_not_charged(table: str) -> None:
    server = Server(httpx.Response(503), httpx.Response(429), ok())
    gemini = client(server, table)

    gemini.generate("Hi", purpose="test")

    assert len(server.requests) == 3
    assert gemini.ledger.spent() == Decimal("0.0008")


def test_a_call_that_may_have_been_billed_stays_charged(table: str) -> None:
    server = Server(httpx.ReadTimeout("slow"), ok())
    gemini = client(server, table)

    gemini.generate("Hi", purpose="test")

    assert gemini.ledger.spent() > Decimal("0.0008")


def test_bad_request_is_not_retried_or_charged(table: str) -> None:
    server = Server(httpx.Response(400, json={"error": {"message": "unknown field"}}))
    gemini = client(server, table)

    with pytest.raises(FetchError, match="HTTP 400: unknown field"):
        gemini.generate("Hi", purpose="test")
    assert len(server.requests) == 1
    assert gemini.ledger.spent() == 0


def test_tool_calls_are_returned_with_the_steps_to_send_back(table: str) -> None:
    def delta(kind: str, **values: str) -> dict[str, Any]:
        return {"event_type": "step.delta", "index": 1, "delta": {"type": kind, **values}}

    body = sse(
        {"event_type": "step.start", "index": 0, "step": {"type": "thought", "signature": "abc"}},
        {
            "event_type": "step.start",
            "index": 1,
            "step": {"type": "function_call", "id": "c1", "name": "search", "arguments": {}},
        },
        delta("arguments_delta", arguments='{"q": '),
        delta("arguments_delta", arguments='"pump"}'),
        completed(),
    )
    server = Server(httpx.Response(200, content=body))

    reply = client(server, table).generate("Find it", purpose="test")

    [call] = reply.calls
    assert (call.id, call.name, call.arguments) == ("c1", "search", {"q": "pump"})
    assert reply.steps == [
        {"type": "thought", "signature": "abc"},
        {"type": "function_call", "id": "c1", "name": "search", "arguments": {"q": "pump"}},
    ]


@pytest.mark.parametrize(
    "body",
    [
        sse({"event_type": "error", "error": {"message": "boom"}}),
        b"data: {not json\n\n",
        sse(),  # ended without saying it completed
    ],
    ids=["error event", "garbage", "cut off"],
)
def test_a_broken_stream_fails_and_stays_charged(table: str, body: bytes) -> None:
    gemini = client(Server(httpx.Response(200, content=body)), table)

    with pytest.raises(FetchError):
        gemini.generate("Hi", purpose="test")
    assert gemini.ledger.spent() > 0


def test_a_saved_response_is_replayed_without_a_call(table: str, tmp_path: Path) -> None:
    server = Server()
    gemini = client(server, table, cache=tmp_path)

    first = gemini.generate("Hi", purpose="test")
    second = gemini.generate("Hi", purpose="test")
    gemini.generate("Something else", purpose="test")

    assert second == first
    assert len(server.requests) == 2


def test_the_key_never_reaches_errors_logs_or_saved_files(
    table: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    echo = {"error": {"message": f"bad key {KEY.get_secret_value()}"}}
    gemini = client(Server(ok(), httpx.Response(403, json=echo)), table, cache=tmp_path)
    gemini.generate("Hi", purpose="test")

    with pytest.raises(FetchError) as caught:
        gemini.generate("Again", purpose="test")

    seen = str(caught.value) + caplog.text + "".join(p.read_text() for p in tmp_path.iterdir())
    assert KEY.get_secret_value() not in seen


def test_an_image_is_reserved_by_its_tokens_not_its_bytes(table: str) -> None:
    server = Server()
    image = {"type": "image", "data": "A" * 1_000_000, "mime_type": "image/png"}
    history = [{"type": "user_input", "content": [image]}]

    # A million bytes read as tokens would be $0.30 and pass this cap.
    client(server, table, cap="0.01").generate(history, purpose="test", max_output_tokens=1000)

    assert server.requests[0]["input"][0]["content"][0]["data"] == image["data"]


def test_the_reason_for_an_error_event_is_kept_without_the_key(table: str) -> None:
    error = {"code": "recitation", "message": f"blocked {KEY.get_secret_value()}"}
    body = sse({"event_type": "error", "error": error})

    with pytest.raises(FetchError, match=r"recitation: blocked \[key\]"):
        client(Server(httpx.Response(200, content=body)), table).generate("Hi", purpose="test")
