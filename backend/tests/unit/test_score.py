import pytest

from app.core.document import Signals
from app.ingestion.score import judge


@pytest.mark.parametrize(
    ("signals", "status", "reason"),
    [
        (Signals(), "blank", ""),
        (Signals(image_coverage=0.98), "unreadable", "no text layer"),
        (Signals(characters=5, drawings=400), "unreadable", "no text layer"),
        (Signals(characters=5000, garbled=0.76), "unreadable", "garbled text layer"),
        (Signals(characters=2000, image_coverage=0.99), "ok", ""),
        (Signals(characters=2000, garbled=0.015), "ok", ""),
        (Signals(characters=8), "ok", ""),
    ],
)
def test_judges_a_page(signals: Signals, status: str, reason: str) -> None:
    assert judge(signals) == (status, reason)
