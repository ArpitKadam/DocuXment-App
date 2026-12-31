# DocuXment

A retrieval-augmented question answering system over US nuclear plant oversight records from the NRC's public ADAMS library. Every answer will cite the exact page it came from.

**This is a rebuild in progress.** So far there is an API with a health check, its two databases, tests, CI, a document downloader and a first PDF parser. Nothing answers questions yet.

## Run it

You need Docker. Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` and `QDRANT_API_KEY` to values of your own.

```sh
docker compose --env-file .env -f infra/compose.yaml up -d --build --wait
curl http://127.0.0.1:8000/api/health
```

PostgreSQL sets its password the first time it starts. To change it later, remove the old data with `docker compose --env-file .env -f infra/compose.yaml down -v`.

## Get the pilot documents

Set `ADAMS_PRIMARY_KEY` in `.env` (free from the [ADAMS developer portal](https://adams-api-developer.nrc.gov/)), then:

```sh
uv run python -m app.ingestion.pilot
```

It saves about 30 PDFs and `manifest.json` under `data/`, which Git ignores. Running it again downloads only what is missing.

Then turn them into pages and blocks, with an image of every page:

```sh
uv run python -m app.ingestion.parse
```

Results go to `data/parsed/` and `data/pages/`. This is the fast parser: it reads the text layer only, so scanned pages are marked unreadable for now.

## Parser benchmark

The fast parser and three heavy ones, run on the same 40 pages on a laptop with a 4 GB GPU. This measures cost only; how accurately each reads a page is not measured yet.

| Parser | Pages parsed | Median s/page | Peak RAM | Peak GPU |
|---|---|---|---|---|
| pdfplumber | 40 of 40 | 0.27 | 0.1 GB | none |
| Docling | 40 of 40 | 1.02 | 2.2 GB | 1.9 GB |
| MinerU `basic` | 40 of 40 | 0.80 | 3.7 GB | 3.6 GB |
| MinerU `standard` | 23 of 40 (out of GPU memory) | 0.89 | 3.3 GB | 3.6 GB |
| PaddleOCR-VL | 40 of 40 | 52.2 | 6.4 GB | 3.7 GB |

PaddleOCR-VL was then dropped as too slow: 50 times Docling's median time, or 17.5 hours per 1,000 pages. Its reading quality was not compared. [Full results and method](docs/evaluation/parsing-cost.md).

## Local model benchmark

All run on a 4 GB laptop GPU. Speed and memory only; search quality is not measured yet.

| Model | Job | Speed | Peak GPU | Peak RAM |
|---|---|---|---|---|
| Granite small r2 | embedding | 114 chunks/s | 0.3 GB | 1.4 GB |
| Qwen3-Embedding-0.6B | embedding | 14 chunks/s | 2.3 GB | 2.0 GB |
| Nemotron-3-Embed-1B | embedding | 10.5 chunks/s | 2.8 GB | 3.0 GB |
| fermi-512 | keyword vectors | 33 chunks/s | 1.7 GB | 1.2 GB |
| Ettin 150M | rerank 30 chunks | 0.50 s | 0.6 GB | 1.6 GB |
| Ettin 400M | rerank 30 chunks | 1.05 s | 1.3 GB | 2.0 GB |
| Qwen3-Reranker-0.6B | rerank 30 chunks | 2.29 s | 2.5 GB | 1.9 GB |

A three-node Qdrant cluster holding 100,000 vectors twice over uses about 1.3 GB of memory. [Full results and method](docs/evaluation/local-models.md).

## Gemini check

`gemini-3.5-flash-lite` handles a tool call, a JSON schema and streaming in one request: first text after 0.84 s, $0.00018 for the two-turn test (one small run). Every call goes through a hard $25 spend cap. [Details](docs/evaluation/gemini-check.md).

## Pilot

32 documents (561 pages): 96% of pages had a readable text layer. The proposed corpus is about 1,900 NRC documents and 39,000 pages across ten plant sites. [Pilot report](docs/evaluation/pilot-report.md).

## Corpus

2,101 NRC documents (1.79 GB): ten plant sites, NRC guidance and 40 research reports, none missing. [Details](docs/evaluation/corpus.md).

## Parser comparison

1,525 factual checks on 300 pages (provisional until the owner's sample check). [Details and limits](docs/evaluation/parser-comparison.md).

| Parser | Checks passed | Tables | Median s/page |
|---|---|---|---|
| Docling | 98.2% | 97.4% | 0.99 |
| MinerU `basic` | 95.1% | 95.7% | 1.06 |
| pdfplumber | 92.7% | 92.5% | 0.41 |
| Gemini 3.5 Flash-Lite | 90.0% (refused 9% of pages) | 79.8% | 3.52 |

## Develop

You also need [uv](https://docs.astral.sh/uv/). It creates `.venv` in the project folder.

```sh
uv sync
docker compose -f infra/compose.test.yaml up -d --wait   # throwaway databases for tests
uv run pytest
uv run ruff format . && uv run ruff check . && uv run mypy
```

To run the API outside Docker, start only the databases and then the server:

```sh
docker compose --env-file .env -f infra/compose.yaml up -d --wait postgres qdrant
uv run uvicorn app.api.main:create_app --factory --reload
```

- [Design](docs/design/2026-12-31-production-rag-design.md): what is being built, and why
- [Task backlog](TASK.md): the order of work and what "done" means for each step

DocuXment is not an official NRC source and does not give safety advice.

## Licence

[Apache 2.0](LICENSE)
