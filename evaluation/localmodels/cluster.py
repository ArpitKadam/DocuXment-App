"""Memory used by a three-node Qdrant cluster, empty and holding test vectors.

docker compose -f infra/compose.cluster.yaml up -d --wait
uv run python evaluation/localmodels/cluster.py
docker compose -f infra/compose.cluster.yaml down -v
"""

import json
import random
import subprocess
import time
from pathlib import Path

from qdrant_client import QdrantClient, models

POINTS, DIMENSIONS, SHARDS, COPIES, BATCH = 100_000, 1024, 6, 2, 500
NAME = "memory_test"


def docker(*arguments: str) -> str:
    result = subprocess.run(["docker", *arguments], capture_output=True, text=True, check=True)  # noqa: S603, S607
    return result.stdout


def memory() -> dict[str, dict[str, int]]:
    """Per node, in MiB: everything charged to the container, and how much is file cache."""
    nodes = {}
    for name in docker("ps", "--format", "{{.Names}}").split():
        if not name.startswith("docuxment-cluster"):
            continue
        total = int(docker("exec", name, "cat", "/sys/fs/cgroup/memory.current"))
        stat = docker("exec", name, "cat", "/sys/fs/cgroup/memory.stat")
        counters = dict(line.split() for line in stat.splitlines())
        nodes[name] = {
            "total": total // 1024**2,
            "process": int(counters["anon"]) // 1024**2,
            "file_cache": int(counters["file"]) // 1024**2,
        }
    return nodes


def main() -> None:
    client = QdrantClient("http://127.0.0.1:46333", api_key="test-only-key", timeout=120)
    time.sleep(10)
    empty = memory()
    if client.collection_exists(NAME):
        client.delete_collection(NAME)
    client.create_collection(
        NAME,
        vectors_config=models.VectorParams(size=DIMENSIONS, distance=models.Distance.COSINE),
        shard_number=SHARDS,
        replication_factor=COPIES,
        # Index small segments too, or a collection this size is partly left unindexed.
        optimizers_config=models.OptimizersConfigDiff(indexing_threshold=1000),
    )
    seeded = random.Random(1)  # noqa: S311  (test vectors, not secrets)
    started = time.monotonic()
    for first in range(0, POINTS, BATCH):
        vectors = [[seeded.random() - 0.5 for _ in range(DIMENSIONS)] for _ in range(BATCH)]
        ids = list(range(first, first + BATCH))
        client.upsert(NAME, models.Batch(ids=ids, vectors=vectors), wait=True)
    loaded = time.monotonic() - started
    while True:
        info = client.get_collection(NAME)
        indexed = info.indexed_vectors_count or 0
        if info.status == models.CollectionStatus.GREEN and indexed >= POINTS * 0.9:
            break
        if time.monotonic() - started > 1800:
            raise TimeoutError(f"only {indexed} of {POINTS} vectors indexed")
        time.sleep(5)
    ready = time.monotonic() - started
    time.sleep(30)
    record = {
        "qdrant": "1.21.0",
        "nodes": 3,
        "points": POINTS,
        "dimensions": DIMENSIONS,
        "shards": SHARDS,
        "copies": COPIES,
        "load_seconds": round(loaded),
        "index_seconds": round(ready - loaded),
        "indexed_vectors": client.get_collection(NAME).indexed_vectors_count,
        "memory_empty": empty,
        "memory_loaded": memory(),
    }
    target = Path(__file__).resolve().parent / "results" / "qdrant-cluster.json"
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
