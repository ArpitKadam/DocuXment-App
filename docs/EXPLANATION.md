# Work log

## 2026-12-31 — Task 1: remove the old project
- **What changed:** Deleted the hackathon app (`api.py`, `flask_app.py`, `rag_logic.py`, `utils/`, `templates/`, `static/`, `requirements.txt`, `apt.txt`, `claim_log.db`, `llm_model_comparison.md`, `rag_flowchart.png`, committed `__pycache__/`). Added the Apache 2.0 licence, a temporary README and a wider `.gitignore`.
- **How it works:** The repository now holds only planning documents. The Git history was replaced with a single new commit and force-pushed, so the old files and the large PDFs and indexes in past commits are no longer on `main`.
- **How it was verified:** `find` shows only the new files, `.env` and `CLAUDE.local.md`; `git status --ignored` shows both as ignored; `uvx detect-secrets scan` on the 8 files to be committed found 0 secrets; a pattern search for keys and email addresses found none; the `LICENSE` SHA-256 is `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`, the standard Apache 2.0 text.
- **Limitations / follow-ups:** No backup was taken, at the owner's request. A force push does not immediately remove old commits from GitHub's servers; they can stay reachable by commit ID until GitHub cleans them up or Support removes them.

## 2026-12-31 — Project rules for agents
- **What changed:** Added `CLAUDE.md`. Marked Task 1 done in `TASK.md`.
- **How it works:** The agent now creates feature branches, opens pull requests and merges them. It still stops after each task, and still needs fresh permission to rewrite history or change repository settings.
- **How it was verified:** `main` on GitHub holds one commit with 8 files. No code to test yet.

## 2026-12-31 — Task 2: project skeleton, tests and CI
- **What changed:** A uv project with `.venv` in the repository, `GET /api/health`, settings, Compose files for the app and for tests, a Dockerfile, four test groups and a CI workflow.
- **How it works:** `create_app` builds the API from a `Settings` object. The health route connects to PostgreSQL and lists Qdrant collections, and answers 200 only if both work, otherwise 503 with the failing one marked `down`.
- **How it was verified:** `uv run pytest`: 13 passed. A temporary test calling `https://example.com` failed with `SocketConnectBlockedError`. `ruff format --check`, `ruff check` and `mypy` were clean. The full stack, built from the Dockerfile and started with the real `.env`, returned `{"status":"ok","postgres":"ok","qdrant":"ok"}`; so did a local `uvicorn` run. `pip-audit` found no known vulnerabilities.
- **Limitations / follow-ups:** The network block does not cover PostgreSQL's C driver. No `/metrics` endpoint, database schema or migrations yet; they arrive with the first data.
