"""The one way this app calls Gemini: spend cap, saved responses and retries.

Uses the Interactions REST API, always streaming. Gemini stores requests by
default, so every call sends `store: false`, and the caller keeps the history.
"""

import hashlib
import json
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from app.agent.spend import SpendLedger
from app.core.document import utf8_safe
from app.core.http import TRANSIENT_STATUSES, FetchError, check_status, retrying

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
# US dollars per million tokens, gemini-3.5-flash-lite, checked 2026-12-31.
INPUT_PRICE, CACHED_PRICE, OUTPUT_PRICE = Decimal("0.30"), Decimal("0.03"), Decimal("2.50")
MILLION = 1_000_000
NOTHING = (0, 0, 0, 0)
# More than any image costs: the highest documented setting is 2,240 tokens.
IMAGE_TOKENS = 5000


class FunctionCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any]


class Reply(BaseModel):
    text: str
    calls: list[FunctionCall]
    # The model's steps, to be appended to the history unchanged on the next turn.
    steps: list[dict[str, Any]]
    status: str
    input_tokens: int
    output_tokens: int
    thought_tokens: int
    cached_tokens: int
    cost_usd: Decimal


def cost(input_tokens: int, output_tokens: int, cached_tokens: int = 0) -> Decimal:
    """`output_tokens` includes thinking, which is billed as output."""
    return (
        (input_tokens - cached_tokens) * INPUT_PRICE
        + cached_tokens * CACHED_PRICE
        + output_tokens * OUTPUT_PRICE
    ) / MILLION


def most_input_tokens(body: dict[str, Any]) -> int:
    """No fewer than the request holds: a token is at least one byte of text."""
    images = 0

    def without_images(value: Any) -> Any:
        nonlocal images
        if isinstance(value, list):
            return [without_images(item) for item in value]
        if not isinstance(value, dict):
            return value
        if value.get("type") == "image" and "data" in value:
            images += 1
            return {**value, "data": ""}
        return {key: without_images(item) for key, item in value.items()}

    text = json.dumps(without_images(body)).encode()
    return len(text) + images * IMAGE_TOKENS


class _Stream:
    """Puts the steps back together from server-sent events."""

    def __init__(self, on_text: Callable[[str], None] | None) -> None:
        self.on_text = on_text
        self.steps: dict[int, dict[str, Any]] = {}
        self.arguments: dict[int, str] = {}
        self.text: list[str] = []
        self.finished: dict[str, Any] | None = None

    def read(self, line: str) -> None:
        data = line.removeprefix("data:").strip()
        if not line.startswith("data:") or not data or data == "[DONE]":
            return
        event = json.loads(data)
        kind = event.get("event_type")
        if kind == "step.start":
            self.steps[event["index"]] = dict(event["step"])
        elif kind == "step.delta":
            self._delta(event["index"], event["delta"])
        elif kind == "interaction.completed":
            self.finished = event["interaction"]
        elif kind == "error":
            detail = event.get("error") or {}
            reason = f"{detail.get('code', '')}: {detail.get('message', '')}"[:300]
            raise FetchError(f"Gemini reported an error while answering ({reason})")

    def _delta(self, index: int, delta: dict[str, Any]) -> None:
        step = self.steps.setdefault(index, {"type": "model_output"})
        if delta["type"] == "text":
            content = step.setdefault("content", [{"type": "text", "text": ""}])
            content[0]["text"] += delta["text"]
            self.text.append(delta["text"])
            if self.on_text:
                self.on_text(delta["text"])
        elif delta["type"] == "arguments_delta":
            self.arguments[index] = self.arguments.get(index, "") + delta["arguments"]
        elif delta["type"] == "thought_signature":
            step["signature"] = delta["signature"]

    def result(self) -> tuple[list[dict[str, Any]], list[FunctionCall]]:
        for index, text in self.arguments.items():
            self.steps[index]["arguments"] = json.loads(text)
        steps = [self.steps[index] for index in sorted(self.steps)]
        calls = [FunctionCall.model_validate(s) for s in steps if s["type"] == "function_call"]
        return steps, calls


class Gemini:
    def __init__(
        self,
        client: httpx.Client,
        key: SecretStr,
        ledger: SpendLedger,
        model: str,
        cache_dir: Path | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._key = key
        self.ledger = ledger
        self.model = model
        self._cache_dir = cache_dir
        self._sleep = sleep

    def generate(
        self,
        history: str | list[dict[str, Any]],
        *,
        purpose: str,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        schema: dict[str, Any] | None = None,
        max_output_tokens: int = 2048,
        on_text: Callable[[str], None] | None = None,
    ) -> Reply:
        """`cache_dir` is for benchmarks only: answers to users are never reused."""
        body: dict[str, Any] = {
            "model": self.model,
            "input": history,
            "store": False,
            "stream": True,
            "generation_config": {
                "max_output_tokens": max_output_tokens,
                "thinking_level": "minimal",
            },
        }
        if system:
            body["system_instruction"] = system
        if tools:
            body["tools"] = tools
        if schema:
            body["response_format"] = {
                "type": "text",
                "mime_type": "application/json",
                "schema": schema,
            }

        saved = self._saved_file(body)
        if saved and saved.is_file():
            reply = Reply.model_validate_json(saved.read_text(encoding="utf-8"))
            if on_text:
                on_text(reply.text)
            return reply

        worst_case = cost(most_input_tokens(body), max_output_tokens)
        reply = retrying(lambda: self._send(body, purpose, worst_case, on_text), self._sleep)
        if saved:
            saved.parent.mkdir(parents=True, exist_ok=True)
            partial = saved.with_suffix(".part")
            partial.write_text(reply.model_dump_json(), encoding="utf-8")
            partial.replace(saved)
        return reply

    def _saved_file(self, body: dict[str, Any]) -> Path | None:
        if not self._cache_dir:
            return None
        request = json.dumps(body, sort_keys=True).encode()
        return self._cache_dir / f"{hashlib.sha256(request).hexdigest()}.json"

    def _send(
        self,
        body: dict[str, Any],
        purpose: str,
        worst_case: Decimal,
        on_text: Callable[[str], None] | None,
    ) -> Reply:
        call_id = self.ledger.reserve(purpose, worst_case)
        stream = _Stream(on_text)
        try:
            with self._client.stream(
                "POST",
                URL,
                json=body,
                headers={"x-goog-api-key": self._key.get_secret_value()},
                timeout=60,
            ) as response:
                if response.status_code != 200:
                    self.ledger.settle(call_id, Decimal(0), NOTHING)  # refused, so not billed
                    self._refused(response)
                for line in response.iter_lines():
                    stream.read(line)
            steps, calls = stream.result()
        except httpx.ConnectError:
            self.ledger.settle(call_id, Decimal(0), NOTHING)  # never arrived
            raise
        except httpx.RequestError as error:
            if stream.text:  # part of the answer is already out, so do not start again
                raise FetchError(f"stream broke: {type(error).__name__}") from error
            raise
        except FetchError as error:  # its text comes from outside, so hide the key
            raise FetchError(self._hide_key(str(error))) from None
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            raise FetchError(f"unreadable response: {type(error).__name__}") from error
        if stream.finished is None:
            raise FetchError("the response stopped before it was complete")

        usage = stream.finished.get("usage") or {}
        input_tokens = usage.get("total_input_tokens", 0) + usage.get("total_tool_use_tokens", 0)
        output_tokens = usage.get("total_output_tokens", 0)
        thought_tokens = usage.get("total_thought_tokens", 0)
        cached_tokens = usage.get("total_cached_tokens", 0)
        spent = worst_case
        if usage:
            spent = cost(input_tokens, output_tokens + thought_tokens, cached_tokens)
            tokens = (input_tokens, output_tokens, thought_tokens, cached_tokens)
            self.ledger.settle(call_id, spent, tokens)
        return Reply(
            text=utf8_safe("".join(stream.text)),
            calls=calls,
            steps=steps,
            status=stream.finished.get("status", "unknown"),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thought_tokens=thought_tokens,
            cached_tokens=cached_tokens,
            cost_usd=spent,
        )

    def _hide_key(self, text: str) -> str:
        return text.replace(self._key.get_secret_value(), "[key]")

    def _refused(self, response: httpx.Response) -> None:
        if response.status_code in TRANSIENT_STATUSES:
            check_status(response)
        response.read()
        try:
            detail = str(response.json()["error"]["message"])[:300]
        except (ValueError, KeyError, TypeError):
            detail = ""
        detail = self._hide_key(detail)
        raise FetchError(f"HTTP {response.status_code}: {detail}".rstrip(": "))
