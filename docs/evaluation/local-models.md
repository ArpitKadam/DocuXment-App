# Local models: speed and memory

Can each model in the design run on the development laptop, and at what cost? How well each one finds the right page is a separate question, answered by the search experiments (Task 16).

**Every model runs on the 4 GB GPU, with no failures.** Not every combination fits at once, and only one reranker is fast enough at 30 candidates.

## Embedding models

| Model | Size | Query (median) | Chunks/s | Time for 10,000 chunks | Peak GPU | Peak RAM |
|---|---|---|---|---|---|---|
| Granite small English r2 | 384 dimensions | 32 ms | 114 | 1.5 min | 0.3 GB | 1.4 GB |
| Qwen3-Embedding-0.6B | 1024 dimensions | 125 ms | 14 | 12 min | 2.3 GB | 2.0 GB |
| Nemotron-3-Embed-1B | 2048 dimensions | 78 ms | 10.5 | 16 min | 2.8 GB | 3.0 GB |
| fermi-512 (keyword, SPLADE-style) | about 215 terms per chunk | 31 ms | 33 | 5 min | 1.7 GB | 1.2 GB |

BM25 needs no model: Qdrant computes it on the server.

## Rerankers

One batch is one question scored against 30 chunks, the work a single search does.

| Model | Median | Worst | Pairs/s | Peak GPU | Peak RAM |
|---|---|---|---|---|---|
| Ettin 150M | 0.50 s | 1.14 s | 52 | 0.6 GB | 1.6 GB |
| Ettin 400M | 1.05 s | 1.80 s | 27 | 1.3 GB | 2.0 GB |
| Qwen3-Reranker-0.6B | 2.29 s | 2.86 s | 13 | 2.5 GB | 1.9 GB |

The target is search including reranking under 1 second at p95. At 30 candidates only Ettin 150M has room, and its median already uses half of that. Task 15 and 16 have to choose the candidate count with this in mind.

## What fits together

The GPU column is for one model alone. Granite, fermi and Ettin 150M together add up to about 2.6 GB and fit. Nemotron with the Qwen3 reranker (5.3 GB) does not. Combinations were not loaded together here.

## Three-node Qdrant cluster

100,000 random 1024-dimension vectors, 6 shards, 2 copies of each, all three nodes on the laptop.

| Per node | Empty | Loaded |
|---|---|---|
| Total memory | 75 MiB | 400 to 427 MiB |
| of which the Qdrant process | 71 MiB | 54 to 84 MiB |
| of which file cache (vectors and index) | 0 | about 325 MiB |

The whole cluster takes about 1.3 GB, so it fits. Most of it is file cache: the operating system can reclaim it, at the price of slower searches. `docker stats` hides most of this, so the figures are read from each container's cgroup counters. Loading took 148 s. Payloads and keyword vectors were not included, so a real collection will be larger.

## How it was measured

- Ryzen 7 7435HS, 16 GB RAM, RTX 3050 Laptop 4 GB, Windows 11. PyTorch 2.14.1 (CUDA 13.0), Transformers 5.27.1, Sentence Transformers 5.7.0. Models in bfloat16, fermi in float32.
- Text: chunks of up to 1,500 characters cut from the parsed pilot documents. 16 batches of 8 chunks, 10 single questions, and 10 rerank batches of 30 chunks. One run.
- The first batch after loading is slower, so read the median, not the worst case. Load times were 17 to 45 s and include starting PyTorch.
- RAM is the peak resident memory of the process. GPU is the rise in total GPU memory over what was in use before.

Saved results: [`evaluation/localmodels/results/`](../../evaluation/localmodels/results/).

## Run it again

```sh
uv sync --project backend/localmodels
uv run --project backend/localmodels --env-file .env python backend/localmodels/download.py
uv run python -m app.ingestion.parse
uv run python evaluation/localmodels/run.py

docker compose -f infra/compose.cluster.yaml up -d --wait
uv run python evaluation/localmodels/cluster.py
docker compose -f infra/compose.cluster.yaml down -v
```

The models take about 7.4 GB of disk. The fermi download needs `HF_TOKEN` in `.env`; a fine-grained token must also have read access to public gated repositories.
