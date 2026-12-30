# Architecture

How the repository is built now. The planned system is in [the design document](design/2026-12-31-production-rag-design.md).

## Current state

A skeleton: one API with a health check, and its two databases.

```
backend/src/app/
  core/       settings.py (configuration), health.py (database checks)
  api/        main.py (the FastAPI app)
backend/tests/
  unit/  hermetic/  regression/  redteam/
infra/        compose.yaml (run), compose.test.yaml (tests), backend.Dockerfile
.github/      CI workflow
docs/         design, architecture, task plans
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

## Rules the code keeps

- `api` depends on `core`; `core` depends on neither the API nor the UI.
- Settings come from `core/settings.py` only. Secrets are `SecretStr`, and validation errors do not print input values, because that would print other keys from `.env`.
- A public endpoint never returns error text, hosts or keys. Details go to the log as the error type.
- Database clients are synchronous; FastAPI runs those routes in a thread pool.
- Published ports bind to `127.0.0.1`. The image build context is an allow-list (`.dockerignore`).
- A red-team test fails if a `.env` file or anything shaped like a key would be committed.
- Tests reach only this machine (`pytest-socket`). PostgreSQL's C driver is outside that block.

## CI

`.github/workflows/ci.yml` runs on every pull request and on `main`: lint and types, unit tests (Linux and Windows), hermetic, regression, red team, a container build with a live health check, and secret and dependency scans. `all-checks` passes only if all of them do.
