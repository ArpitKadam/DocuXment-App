# Task 2 plan: project skeleton, tests and CI

**Goal:** a runnable, tested skeleton. `GET /api/health` reports PostgreSQL and Qdrant, tests cannot reach the internet, and every test runs on each pull request.

**Done when:** CI is green on the pull request, a deliberate outside connection fails its test, and `/api/health` reports both databases as working.

## Decisions

- `pyproject.toml`, `uv.lock` and `.venv` sit at the repository root. Code is in `backend/src/app`, tests in `backend/tests`.
- Only the folders this task needs are created (`core`, `api`). The others arrive with their first code.
- Database clients are synchronous. FastAPI runs them in its thread pool, which avoids the async PostgreSQL event-loop problem on Windows.
- Tests use a second, throwaway Compose stack (`infra/compose.test.yaml`) on its own ports with in-memory storage. No test library for containers is added.
- Published ports bind to `127.0.0.1` only.
- The Docker build context is an allow-list, so `.env` and `data/` cannot enter an image.
- Actions are pinned to commit IDs; images to exact versions.

## Files

| File | Purpose |
|---|---|
| `backend/src/app/core/settings.py` | `Settings`, read from the environment and `.env` |
| `backend/src/app/core/health.py` | `postgres_is_up(settings)`, `qdrant_is_up(client)` |
| `backend/src/app/api/main.py` | `create_app(settings)` and `GET /api/health` |
| `infra/compose.yaml`, `infra/compose.test.yaml`, `infra/backend.Dockerfile`, `.dockerignore` | Run and build |
| `.github/workflows/ci.yml` | Checks on every pull request and on `main` |

## Tests, written first

| Group | Cases |
|---|---|
| Unit | Settings load and ignore unknown keys; a missing or empty secret is rejected; secrets never appear in errors or `repr`; an outside connection is blocked |
| Hermetic | Health is 200 with both up; 503 with a wrong Qdrant key; 503 with PostgreSQL unreachable |
| Regression | The API's routes, methods and response fields match a saved snapshot |
| Red team | A failing health check leaks no password, key, host or error text, in the response or the logs; ports bind to this machine only; the image build cannot see secrets; no `.env` or key would be committed |

## Steps

- [x] Write the tests and see them fail because `app` has no code.
- [x] Add settings, health checks and the app; make unit and red-team tests pass.
- [x] Add the Compose files; make hermetic and regression tests pass.
- [x] Add the Dockerfile; run the full stack and call `/api/health` with the real `.env`.
- [x] Add CI; open the pull request and fix whatever fails.
- [x] Update `README.md`, `docs/ARCHITECTURE.md` and `TASK.md`; merge.

## Limits

The network block works on Python sockets. PostgreSQL's C driver opens its own connections, so it is not covered; tests point it at `127.0.0.1` only.
