"""The real responses saved by evaluation/gemini/check.py must still be read the same way."""

import json
from pathlib import Path

from app.agent.gemini import _Stream

RESULTS = Path(__file__).resolve().parents[3] / "evaluation" / "gemini" / "results"


def replay(name: str) -> _Stream:
    stream = _Stream(None)
    for line in (RESULTS / name).read_text(encoding="utf-8").splitlines():
        stream.read(line)
    return stream


def test_the_tool_call_turn() -> None:
    stream = replay("turn1.sse")
    _, [call] = stream.result()

    assert (call.name, call.arguments) == ("latest_inspection", {"docket": "05000325"})
    assert stream.finished is not None
    assert stream.finished["status"] == "requires_action"


def test_the_streamed_json_answer_turn() -> None:
    stream = replay("turn2.sse")

    assert json.loads("".join(stream.text)) == {"docket": "05000325", "findings": 2}
    assert stream.finished is not None
    assert stream.finished["usage"]["total_output_tokens"] > 0
