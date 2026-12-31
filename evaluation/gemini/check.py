"""One real conversation: tool use, a JSON schema and streaming in the same request.

    GEMINI_SPEND_CAP_USD=0.10 uv run python evaluation/gemini/check.py

Costs well under a cent. Needs GEMINI_API_KEY in .env and the PostgreSQL container.
"""

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import httpx

from app.agent.gemini import Gemini, Reply
from app.agent.spend import SpendLedger
from app.core.http import FetchError
from app.core.settings import GeminiSettings

RESULTS = Path(__file__).resolve().parent / "results"
QUESTION = "How many findings did the latest inspection at docket 05000325 report? Use the tool."
TOOL = {
    "type": "function",
    "name": "latest_inspection",
    "description": "The latest inspection report for a docket number.",
    "parameters": {
        "type": "object",
        "properties": {"docket": {"type": "string"}},
        "required": ["docket"],
    },
}
SCHEMA = {
    "type": "object",
    "properties": {"docket": {"type": "string"}, "findings": {"type": "integer"}},
    "required": ["docket", "findings"],
}
TOOL_RESULT = {"report": "IR 2024-001", "findings": 2}


class Recorder(httpx.HTTPTransport):
    """Keeps a copy of each response body, without its headers, for replay in CI."""

    def __init__(self) -> None:
        super().__init__()
        self.bodies: list[bytearray] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        request.headers["accept-encoding"] = "identity"  # save readable text
        response = super().handle_request(request)
        body = bytearray()
        self.bodies.append(body)
        source = cast(httpx.SyncByteStream, response.stream)

        class Copy(httpx.SyncByteStream):
            def __iter__(self) -> Iterator[bytes]:
                for chunk in source:
                    body.extend(chunk)
                    yield chunk

            def close(self) -> None:
                source.close()

        response.stream = Copy()
        return response


def turn(
    gemini: Gemini, history: list[dict[str, Any]], schema: Any
) -> tuple[Reply, dict[str, Any]]:
    first: list[float] = []
    started = time.monotonic()
    reply = gemini.generate(
        history,
        purpose="api-check",
        tools=[TOOL],
        schema=schema,
        max_output_tokens=512,
        on_text=lambda _: first.append(time.monotonic() - started),
    )
    record = reply.model_dump(mode="json", exclude={"steps", "calls", "text"})
    record |= {
        "seconds": round(time.monotonic() - started, 2),
        "seconds_to_first_text": round(first[0], 2) if first else None,
        "text_chunks": len(first),
        "text": reply.text,
        "tool_calls": [{"name": c.name, "arguments": c.arguments} for c in reply.calls],
    }
    return reply, record


def main() -> None:
    settings = GeminiSettings()
    ledger = SpendLedger(settings.postgres_connection(), settings.gemini_spend_cap_usd)
    recorder = Recorder()
    record: dict[str, Any] = {"model": settings.gemini_model, "schema_with_tools": True}
    with httpx.Client(transport=recorder) as client:
        gemini = Gemini(client, settings.gemini_api_key, ledger, settings.gemini_model)
        history: list[dict[str, Any]] = [
            {"type": "user_input", "content": [{"type": "text", "text": QUESTION}]}
        ]
        schema: Any = SCHEMA
        try:
            reply, first = turn(gemini, history, schema)
        except FetchError as error:
            record |= {"schema_with_tools": False, "refusal": str(error)}
            schema = None
            reply, first = turn(gemini, history, schema)
        history += reply.steps
        history += [
            {
                "type": "function_result",
                "name": call.name,
                "call_id": call.id,
                "result": [{"type": "text", "text": json.dumps(TOOL_RESULT)}],
            }
            for call in reply.calls
        ]
        answer, second = turn(gemini, history, schema)

    record["turns"] = [first, second]
    try:
        record["answer"] = json.loads(answer.text)
    except ValueError:
        record["answer"] = None
    record["total_spent_usd"] = str(ledger.spent())
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "check.json").write_text(json.dumps(record, indent=2) + "\n", "utf-8", newline="\n")
    for number, body in enumerate(recorder.bodies[-2:], start=1):
        (RESULTS / f"turn{number}.sse").write_bytes(bytes(body))
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
