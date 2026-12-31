"""The fixed inputs every local model is timed on."""

from localmodels.batches import build


def test_batches_have_the_sizes_the_benchmark_states() -> None:
    texts = [f"page {number} " * 200 for number in range(400)]

    batches = build(texts)

    assert [len(batch) for batch in batches["documents"]] == [8] * 16
    assert [len(batch) for batch in batches["query"]] == [1] * len(batches["query"])
    assert all(len(b["documents"]) == 30 for b in batches["rerank"])
    assert all(len(text) <= 1500 for batch in batches["documents"] for text in batch)


def test_the_same_pages_give_the_same_batches() -> None:
    texts = ["reactor coolant pump seal " * 100] * 300

    assert build(texts) == build(texts)


def test_too_little_text_is_refused_not_repeated() -> None:
    try:
        build(["short"])
    except ValueError as error:
        assert "not enough text" in str(error)
    else:
        raise AssertionError("expected a ValueError")
