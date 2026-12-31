"""Speed and peak memory must be saved for every local model and the cluster."""

import json
from pathlib import Path

from localmodels.batches import BATCH_SIZE, CANDIDATES, DOCUMENT_BATCHES, QUERIES

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "evaluation" / "localmodels" / "results"
NAMES = [
    "granite-small",
    "qwen3-embed",
    "nemotron-embed",
    "fermi-512",
    "ettin-150m",
    "ettin-400m",
    "qwen3-rerank",
]


def test_every_model_has_speed_and_memory() -> None:
    for name in NAMES:
        record = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
        assert record["failures"] == [], name
        assert record["peak_ram_gb"] > 0 and record["peak_gpu_gb"] > 0, name
        if record["kind"] == "rerank":
            assert record["timings"]["rerank"]["batches"] == len(QUERIES), name
            assert CANDIDATES == 30
        else:
            assert record["timings"]["documents"]["batches"] == DOCUMENT_BATCHES, name
            assert record["timings"]["query"]["batches"] == len(QUERIES), name
            assert BATCH_SIZE == 8


def test_the_cluster_was_measured_on_all_three_nodes() -> None:
    record = json.loads((RESULTS / "qdrant-cluster.json").read_text(encoding="utf-8"))

    assert len(record["memory_empty"]) == len(record["memory_loaded"]) == 3
    assert record["indexed_vectors"] > 0
