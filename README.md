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

Docling, MinerU and PaddleOCR-VL are measured against the fast parser on the same pages: [speed, memory and failures](docs/evaluation/parsing-cost.md).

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
