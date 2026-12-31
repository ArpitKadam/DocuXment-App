# Architecture

How the repository is built now. The planned system is in [the design document](design/2026-12-31-production-rag-design.md).

## Current state

One API with a health check, its two databases, and command-line steps that download ADAMS documents and parse them into pages.

```
backend/src/app/
  core/       settings.py (configuration), health.py (database checks), document.py (parser output), http.py (retries)
  api/        main.py (the FastAPI app)
  agent/      gemini.py (the Gemini client), spend.py (cost records and the cap)
  ingestion/  adams.py (search), download.py (files and manifest), pilot.py and corpus.py (entry points)
              parse.py (entry point), pdfplumber_parser.py, render.py, score.py
              adapters.py (heavy parsers' output into blocks)
backend/parsers/  protocol.py, and one uv project each for docling/, mineru/, paddle/
evaluation/parsing/  cost runs (run.py, measure.py) and the 300-page comparison (sample.py, checks.py, gemini_run.py, score.py, make_review.py)
backend/localmodels/  a fourth uv project: model catalog, download, GPU worker
evaluation/localmodels/  run.py, cluster.py, batches.py, saved results
evaluation/gemini/  check.py (a real call) and its saved responses
evaluation/corpus/ results of the full download
evaluation/pilot/  corpus size search and pilot page statistics
backend/tests/
  unit/  hermetic/  regression/  redteam/
infra/        compose.yaml (run), compose.test.yaml (tests), compose.cluster.yaml (three Qdrant nodes), backend.Dockerfile
.github/      CI workflow
docs/         design, architecture, task plans, evaluation reports
pyproject.toml, uv.lock   Python project; .venv is created beside them
.env.example  names of the required keys
```

Local only, ignored by Git: `.env` (keys), `.venv/`, and `data/` (downloaded documents, once they exist).

```mermaid
flowchart LR
  C[Client] -->|GET /api/health| A[api/main.py] --> H[core/health.py]
  H --> P[(PostgreSQL)]
  H --> Q[(Qdrant)]
```

```mermaid
flowchart LR
  P[ingestion/pilot.py] --> S[adams.py] -->|key| A[(ADAMS search API)]
  P --> D[download.py] -->|no key| W[(www.nrc.gov PDFs)]
  D --> F[(data/pdfs and data/manifest.json)]
  F --> X[parse.py] --> J[(data/parsed and data/pages)]
```

## Rules the code keeps

- Search results are untrusted: accession numbers are checked before they name a file, only `https://www.nrc.gov/docs/*.pdf` is fetched, and redirects are not followed.
- The ADAMS key is sent to the search API only.
- A file gets its final name only when complete, so `data/pdfs` never holds a half-written PDF.
- The manifest is one JSON file, rewritten atomically. Document records move to PostgreSQL when something needs to query them.

- `api` depends on `core`; `core` depends on neither the API nor the UI.
- Settings come from `core/settings.py` only. Secrets are `SecretStr`, and validation errors do not print input values, because that would print other keys from `.env`.
- A public endpoint never returns error text, hosts or keys. Details go to the log as the error type.
- Database clients are synchronous; FastAPI runs those routes in a thread pool.
- Published ports bind to `127.0.0.1`. The image build context is an allow-list (`.dockerignore`).
- A red-team test fails if a `.env` file or anything shaped like a key would be committed.
- Tests reach only this machine (`pytest-socket`). PostgreSQL's C driver is outside that block.

## Parser output

Every parser produces `ParsedDocument` (`core/document.py`): pages, each with blocks of type `text`, `heading`, `table` or `figure`, in reading order.

- A block's box is left, top, right, bottom as fractions of the page as displayed, so it works at any image size.
- A page is `ok`, `blank` or `unreadable`. An unreadable page has no blocks, so garbled text is never indexed.
- A broken file or page is recorded, not raised. Page images are capped at 25 million pixels and 10,000 pixels a side, and documents at 2,000 pages.
- PDFium and pdfminer must report the same page count. `pdfplumber` is never closed as a whole, because closing it builds every page in the file.
- Text from outside files and responses passes through `utf8_safe`, since half a surrogate pair cannot be saved.
- Parsed files live in `data/parsed/<parser>/` and are redone only when the PDF or the parser version changes.
- Parsing runs in the same process for now. Isolating it is Task 25.

## Heavy parsers

Docling, MinerU and PaddleOCR-VL pull in large libraries that conflict with each other, so each has its own environment under `backend/parsers/` and runs as a separate program. A worker writes one JSON line per page holding the library's own output, so a crash keeps the finished pages. `ingestion/adapters.py` turns that output into blocks; it treats it as untrusted (table spans are capped) and is tested in CI without the libraries.

They are used only by the benchmark so far. Which one parses which page is Task 11. Measured cost: [parsing-cost.md](evaluation/parsing-cost.md); reading quality: [parser-comparison.md](evaluation/parser-comparison.md). PaddleOCR-VL is not used.

## Local models

Embedding and reranking models live in `backend/localmodels/`, a separate environment so PyTorch stays out of the API image. For now they are used only by the benchmark, through the parser workers' protocol. Measured cost: [local-models.md](evaluation/local-models.md).

## Gemini

`agent/gemini.py` is the only code that calls Gemini. It uses the Interactions REST API through `httpx`, not Google's SDK, so nothing retries or continues a call without the app knowing.

- Every request sends `store: false`; the caller keeps the history and appends the model's steps unchanged, thought signatures included.
- Before each attempt, `spend.py` reserves the worst possible cost in PostgreSQL (one byte of request text counted as one token, 5,000 tokens for each image, plus the full output limit). If that would pass the cap, nothing is sent. The real cost replaces it afterwards.
- A call that may have been billed but never finished stays charged at the worst case. Refused and unconnected calls cost nothing.
- The record lives in the PostgreSQL volume. Deleting the volume resets the count, so keep a budget alert on the Google account too.
- Saved responses are keyed by the whole request and are for benchmarks only.
- Check against the live API: [gemini-check.md](evaluation/gemini-check.md).

## CI

`.github/workflows/ci.yml` runs on every pull request and on `main`: lint and types, unit tests (Linux and Windows), hermetic, regression, red team, a container build with a live health check, and secret and dependency scans. `all-checks` passes only if all of them do.
