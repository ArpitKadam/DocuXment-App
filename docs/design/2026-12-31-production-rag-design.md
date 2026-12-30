# DocuXment: production RAG design

Status: **approved on 2026-12-31**. Nothing described here is built yet.
Date: 2026-12-31

Numbers marked *(estimate)* come from seven sample PDFs or from published prices. The pilot (phase 1) replaces them with measurements.

## 1. What we are building

DocuXment answers questions about US nuclear plant oversight and shows the exact page behind every claim. It searches inspection reports, licence changes, event reports, regulations and guidance from the NRC's public ADAMS library. Users can also upload their own files.

Example question it must handle:

> Which plants were cited for the same valve problem since 2021, which regulation applied, and has the related guidance been revised since?

The project has to prove four skills: applied AI, search infrastructure, full-stack engineering and applied science. The proof is measurement. Every component is compared with a simpler alternative, and the results are published even when the simpler one wins.

### Not in scope

- A public live demo
- Pinecone or any other hosted vector database
- A local answering model
- Google login, teams, or password-reset emails
- Legacy `.doc` and `.ppt` files, audio and video
- The agent browsing the web on its own

## 2. Decisions already made

| Topic | Decision |
|---|---|
| Corpus | NRC ADAMS: about 10 plant sites, 2019-2025, plus 300-500 linked guidance documents and older scans; about 2,000 PDFs *(estimate)* |
| Document storage | Local only, in `data/`, ignored by Git |
| Parsing, embeddings, reranking | Local open-source models, benchmarked against each other |
| LLM | One cheap Gemini model, `gemini-3.5-flash-lite`, paid key, **$25 total cap** |
| Gemini parsing | Only as a comparison, on 300 pages |
| Vector database | Qdrant only, self-hosted |
| Agent | LangGraph for the agent flow only; parsing and search are our own code |
| Accounts | Real accounts with isolated uploads and chats, plus an admin role |
| Upload formats | PDF, DOCX, PPTX, Excel (`.xlsx`, `.xls`), CSV, TXT, Markdown, images and links |
| Golden dataset | 300 questions drafted by Claude, all verified by the project owner |
| Choosing a winner | Cheapest and fastest setup that passes every target and is within 3 points of the most accurate |
| Frontend | React, TypeScript and Vite; built last |
| Packages | uv for Python, npm for the frontend |
| Repository | Same repository, history erased, old code deleted |
| Name | DocuXment for now; stored in one setting so it can change |

## 3. System overview

```mermaid
flowchart LR
  subgraph Ingestion
    A[ADAMS downloader] --> S[Safety checks]
    U[User uploads and links] --> S
    S --> P[Page router and parsers]
    P --> C[Chunker]
    P --> L[Link extractor]
  end
  C --> E[Embedding models] --> Q[(Qdrant)]
  L --> G[(PostgreSQL)]
  subgraph Answering
    API[FastAPI] --> AG[LangGraph agent]
    AG --> R[Retriever and reranker]
    AG --> LLM[Gemini client with spend cap]
  end
  R --> Q
  R --> G
  WEB[React app] --> API
```

| Store | Holds |
|---|---|
| `data/` on disk | Original files and page images |
| Qdrant | Chunk vectors, keyword vectors and filter fields |
| PostgreSQL | Accounts, chats, jobs, document records, graph links, run traces, Gemini spending |

### Repository layout

```text
backend/
  src/app/
    core/        settings, data models, errors
    ingestion/   download, safety checks, parsing, chunking, link extraction
    retrieval/   embedding, Qdrant access, fusion, reranking, graph lookup
    agent/       LangGraph steps, tools, Gemini client, spend tracking
    api/         routes, accounts, streaming
    worker/      background jobs
  tests/
evaluation/      golden set, attack set, metrics, benchmark runners, saved results
frontend/        React app (last phase)
infra/           Docker Compose files
docs/
data/            ignored by Git
```

Dependencies point one way: `api` and `worker` use `agent`, `retrieval` and `ingestion`, which use `core`. The Python package is called `app` so a new project name does not touch any imports.

## 4. Getting the documents

- A resumable downloader uses the ADAMS search API to build a **manifest**: accession number, document type, plant docket, date, revision, source URL and file hash.
- It downloads slowly, retries only temporary failures, and never downloads the same file twice.
- Plant sites are chosen for a mix of reactor types, owners and number of findings. The owner approves the list before the full download.
- 10 CFR text and the NRC's published spreadsheets (reactor list, inspection findings) add structured facts for the graph.

Documents and page images are never committed, because some were written by plant operators and may be copyrighted.

## 5. Parsing

### One shared output format

Docling, MinerU and PaddleOCR-VL each run in their own environment, because their dependencies conflict (two of them bring different OpenCV packages). The app calls them as separate programs.

Every parser produces the same structure: document, page, then blocks. A block has a type (text, heading, table, figure), its content, reading order, and its position on the page. Citations and highlighting depend on those positions.

### Page routing

A quick check scores each page on its text layer, garbled characters, image coverage and table lines. Clean pages take the fast parser. Scans, dense tables and figures take a heavier one. If the output fails quality checks, the next parser tries. If all fail, the page is marked unreadable and shown as such, never silently dropped.

### Comparison

| Candidate | Role |
|---|---|
| pdfplumber | Rule-based baseline |
| Docling | Layout and tables, with positions |
| MinerU | Layout, OCR and tables |
| PaddleOCR-VL | Difficult scans; may not fit in 4 GB of GPU memory |
| Gemini | Paid comparison only |

All five run on the same **300 pages**, balanced across clean text, tables, figures and old scans. Full transcriptions would take too long to create, so each page gets about five factual checks, such as "this table cell belongs to this row" or "this sentence comes before that one". Checks are written from the page image, never from a parser's output.

We report the pass rate by page type, pages per minute, peak memory and cost.

### Other formats

All other formats use the same structure. Their citations point to the closest thing each format has to a page:

| Format | Citation points to |
|---|---|
| DOCX, Markdown, web page | Heading |
| PPTX | Slide |
| Excel, CSV | Sheet and row range |
| TXT | Line range |
| Image | Position in the image |

Spreadsheets are split by groups of rows, and every chunk repeats the column headers. Formulas are never run; only saved values are read. Questions that need calculations across a whole sheet, such as totals, are out of scope for now, and the app says so instead of guessing.

## 6. Chunking

Four methods are compared on retrieval quality:

1. Fixed size: baseline only, never the default choice
2. Structure-aware: follows headings, never splits a table, keeps a table with its caption
3. Structure-aware plus semantic splitting: long sections break where the topic changes
4. Parent and child: search small chunks, then give the model the surrounding section

Every chunk starts with a short context line built from known facts: document title, type, plant, date, revision and section. This is free, unlike asking an LLM to write context for each chunk.

## 7. Search

### Collections

- `corpus`: NRC documents, with the domain stored as a filter field: inspections, licensing, events, guidance, regulations
- `uploads`: user files, where every point carries its owner's ID

Domains are filters, not separate databases, because the most valuable questions cross domains.

### Steps

1. The agent writes one or more queries and picks one domain, several or all.
2. Each query runs as a dense vector search and a keyword search in parallel.
3. Reciprocal rank fusion merges the lists.
4. The reranker scores the top candidates.
5. Superseded documents are labelled and ranked below current ones, unless the question asks about the past.

### Comparison

| Stage | Candidates |
|---|---|
| Dense embeddings | Granite small, Qwen3 0.6B, Nemotron 3 1B |
| Keyword search | BM25, fermi (trained on nuclear text) |
| Combination | Dense only, keyword only, hybrid |
| Reranker | None, Ettin 150M, Ettin 400M, Qwen3 Reranker 0.6B, our fine-tuned Ettin 150M |
| Query strategy | Single query, several queries |
| Domain routing | Agent chooses, or always search everything |

One stage changes at a time. Only the best few combinations run end to end.

## 8. Knowledge graph

The graph is stored as two PostgreSQL tables, nodes and links. The questions we need follow one to three links, which SQL handles without a separate graph database.

- **Nodes:** plant unit, document, regulation section, finding, event, guidance revision
- **Links:** cites, violates, applies to, responds to, supersedes
- **Source:** ADAMS metadata, NRC spreadsheets, and pattern matching on docket numbers, accession numbers, 10 CFR sections and guide numbers

Every link records the document and page it came from. We check 100 random links by hand and publish the precision. Multi-step questions run with and without the graph, and if it does not help, the README says so.

## 9. Agent

```mermaid
flowchart TD
  Q[Question] --> F{Follow-up?}
  F -- yes --> RW[Rewrite as a standalone question]
  F -- no --> PL[Plan: domains and queries]
  RW --> PL
  PL --> SE[Search, graph lookup, rerank]
  SE --> OK{Enough evidence?}
  OK -- "no, up to 2 more rounds" --> PL
  OK -- yes --> AN[Answer with citations]
  OK -- "limit reached" --> AN
  AN --> VE[Check citations, numbers and IDs]
  VE --> OUT[Answer, or not found in the documents]
```

**Tools the model can use:** search documents, follow graph links, read a page. All are read-only.

**Rules**

- The rewrite uses the chat history and the documents cited in earlier answers.
- User identity is attached by our code. The model never sees or sets it.
- Hard limits per question: rounds, Gemini calls, tokens, time and cost.
- When a retrieved page contains a chart or difficult table, its image goes to Gemini with the answer request.
- If a citation check fails, the answer is corrected once. After that, the unsupported claim is removed.
- If Gemini is down or the budget is spent, the user gets the best matching passages with a clear message.
- Conversations are saved in PostgreSQL and survive a restart. Gemini's own conversation storage is on by default, so every call turns it off.

**Caching:** benchmark calls are cached by the complete request, including model, prompt and evidence. User-facing answers are not cached. The old app cached by question text alone, which could return an answer about the wrong document.

## 10. Uploads and safety

Uploads run as background jobs on whichever machine hosts the app. The code detects the available hardware and falls back to CPU.

| Risk | Protection |
|---|---|
| Disguised or oversized files | Check the real file type; limit size, pages and decompressed size |
| Malicious files | Parse in an isolated container with no internet, a time limit and a memory limit; never run macros |
| Links to internal systems | Allow only public `http` and `https` addresses; check again after every redirect |
| Hidden instructions | Flag invisible text, tiny fonts, and text that differs from the visible page |
| Instructions aimed at the agent | Pass documents as marked evidence; allow only read-only tools; keep secrets out of prompts |
| Data leaks through the answer | Escape HTML; block remote images; allow links only to cited sources |
| One user reaching another's files | Owner filter applied inside the search code, with automated tests that try to bypass it |

No filter catches every attack, so the design limits what a successful one can do. An **attack set** of about 60 malicious files and 60 harmless lookalikes measures how many attacks succeed and how many safe files are wrongly blocked.

## 11. Accounts and API

- Passwords are hashed with Argon2. Sessions use secure, HTTP-only cookies.
- Users have daily limits on questions and uploads. All users share the $25 cap.
- Administrators manage the corpus, reset passwords and view benchmarks.
- The first administrator is created by a setup command.
- **Agreement before use:** after signing in, users must accept a short notice before they can upload or ask questions. It says that passages and page images may be sent to Google Gemini, that they must have the right to upload their files, that answers can be wrong, and that DocuXment is not an official NRC source or safety advice. The API enforces this, not just the screen. We store the version and time accepted, and ask again if the notice changes.

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/login`, `/logout` | Sign in and out |
| `GET /api/agreement`, `POST /api/agreement` | Read and accept the usage notice |
| `POST /api/documents` | Upload a file or submit a link; returns a job ID |
| `GET /api/documents`, `DELETE /api/documents/{id}` | List and remove own documents |
| `GET /api/jobs/{id}` | Parsing progress and safety warnings |
| `POST /api/conversations/{id}/messages` | Ask a question; streams progress and the answer |
| `GET /api/answers/{id}/trace` | How the answer was found |
| `GET /api/pages/{document}/{page}` | Page image with highlight positions |
| `GET /api/health`, `/metrics` | Health and monitoring |

## 12. Evaluation

### Golden dataset

| Question type | Count |
|---|---|
| Simple lookup | 60 |
| Multi-step across documents | 60 |
| Table | 45 |
| Follow-up conversation | 40 |
| No answer in the documents | 35 |
| Chart or figure | 30 |
| Outdated or superseded document | 30 |
| **Total** | **300** |

Claude drafts each question, answer and source page. The project owner verifies all 300 on a simple local review page. **100 questions are for tuning and 200 are for the final score.** The two groups use different source documents, so tuning cannot leak into the test. Results stay marked provisional until the owner confirms all 300 are checked.

[FermiBench](https://huggingface.co/datasets/atomic-canyon/FermiBench) (156 expert-labelled queries) is a second check for text search. It needs its own documents loaded into a separate collection.

### Targets

| Measure | Target |
|---|---|
| Index accuracy against exact search, top 10 | at least 95% |
| Correct page in the top 10 after reranking | at least 85% |
| Correct answers | at least 80% |
| Citations that support the claim | at least 95% |
| Admits the answer is not in the documents | at least 90% |
| Search time including reranking, p95 | under 1 second |
| First words of the answer, p95 | under 6 seconds |
| Gemini cost per question | under $0.02 |
| Cross-user leaks | zero |
| Successful attacks | under 5% |

Targets may be adjusted once, after the pilot and before any test score exists.

### Choosing the default setup

1. Keep only setups that pass every target.
2. Pick the cheapest and fastest one within 3 points of the most accurate, measured on the same questions.
3. If none is that close, use the most accurate one that passes.
4. Publish confidence intervals. If the data cannot separate two setups, say so.

### Grading

Code checks numbers, IDs, citations and refusals. Gemini grades the wording of answers. Because the same cheap model writes and grades, the owner also grades a sample of 50, and we publish how often the two agree.

### Index and scale benchmarks

- **Recall vs throughput:** compare Qdrant's approximate search with its exact search across `m`, `ef_construct`, `hnsw_ef` and compression settings. Record recall@k, p50/p95/p99, queries per second and memory. Plot the curve and mark the chosen point.
- **Two datasets, reported separately:** our corpus with real questions, and a public dataset of about 1M vectors (first choice: Cohere Wikipedia 1M, 768 dimensions, if its licence allows; otherwise GloVe-100), because our corpus is too small to stress an index.
- **Cluster:** three Qdrant nodes in Docker, with different shard counts and one or two copies of each shard.
- **Failures under load:** restart one node, then lose one permanently. Record errors, recovery time and recall.
- **Limit we state openly:** all nodes share one laptop, so this proves failover and configuration, not real scaling gains.

Load tests cover search only, so they cost nothing in Gemini calls.

## 13. Budget

Based on $0.30 per 1M input tokens and $2.50 per 1M output tokens for `gemini-3.5-flash-lite`, checked 2026-12-30.

| Use | Estimate |
|---|---|
| Gemini parsing comparison, 300 pages | $0.60 |
| Development runs: 6 x 50 questions | $5.50 |
| Tuning runs: 3 x 100 questions | $5.50 |
| Final test: 2 setups x 200 questions | $7.30 |
| Practice questions for reranker training | $1.10 |
| Live red-team run: 60 attacks | $0.90 |
| Manual testing | $3.00 |
| Reserve | $1.10 |
| **Total** | **$25.00** |

The Gemini client records every call and refuses new ones at the cap. The two final setups are the full agent and a plain one-search pipeline.

## 14. Reranker fine-tuning

We fine-tune Ettin 150M on practice questions generated from documents that appear in neither golden group. Success means a better page ranking on the test set without missing the speed target. If training does not fit in 4 GB of GPU memory, we use smaller batches, then CPU. If that is impractical, we report the attempt and keep the original model.

## 15. Testing, monitoring and deployment

### Tests

| Kind | What it covers | Rules |
|---|---|---|
| **Unit** | Pure logic: chunking, ID patterns, rank fusion, spend cap, link checks, permissions | No containers; runs in seconds |
| **Hermetic integration** | API, PostgreSQL, Qdrant, the agent flow, uploads | Temporary databases in containers with pinned versions; everything local and repeatable |
| **Regression** | Parser output, search quality, prompts, and every bug we fix | Compared with approved results saved in the repository |
| **Red team** | Malicious files, links and instructions, and attempts to reach other users' data | The full attack set from section 10 runs every time |

**Hermetic means:**

- No internet. The test run blocks every outside connection, so an accidental call fails the test.
- No API keys, GPU or model downloads. Gemini, embedding models and rerankers are replaced by small stand-ins with fixed outputs.
- Fixed clock, fixed random seeds, and a fresh database for each test run.
- Test documents are small files we write ourselves, never NRC documents.

**Regression rules:**

- A bug fix starts with a test that fails because of the bug.
- Parser snapshots change only on purpose, and the change is visible in review.
- Search quality is checked on a small fixed collection with saved vectors. The check fails if it drops below the approved result.

**Red-team rules:**

- The stand-in model is **fully hijacked**: it does whatever the attacker's text says. The tests then prove that our code still prevents leaks, unsafe links and access to other users' files. This is stricter than hoping the real model refuses.
- A live run against Gemini measures how often attacks succeed in practice. Its responses are saved and replayed in CI, so the real behavior is also checked on every pull request.
- The live run is repeated when the model or prompts change, within the budget.
- Every new attack we discover is added to the set permanently.

### Continuous integration

Each task is delivered as a pull request. GitHub Actions runs **every test** on every pull request, and again after merging to `main`:

1. Formatting, linting and type checks
2. Unit tests on Linux and Windows
3. Hermetic integration tests on Linux
4. Regression tests on Linux
5. Red-team tests on Linux
6. Container build
7. Scans for leaked secrets and vulnerable dependencies
8. Frontend checks and browser tests, once phase 9 starts

A pull request cannot be merged until all of them pass; the owner turns on that rule in GitHub. CI needs no secrets, so it also works for pull requests from forks.

**Benchmarks are not tests.** Runs that need a GPU, real models or paid Gemini calls are started by hand. They save their results, and CI checks against those saved results.

### Operations

- **Monitoring:** every answer stores its steps, timings, tokens and cost. Logs are structured and never contain passwords, keys or document text.
- **Databases:** PostgreSQL and Qdrant run as Docker containers, so neither is installed on the machine. Their data lives in Docker volumes and survives restarts.
- **Deployment:** Docker Compose, with options for CPU, GPU and the three-node Qdrant cluster. The same setup runs on a laptop or a Linux server.

## 16. Phases

Each phase becomes a group of tasks in `TASK.md`. Work stops after every task for review and commit.

| Phase | Result | Done when |
|---|---|---|
| 0. Clean start | Old code removed, new project skeleton, clean history | Checks pass on an empty project; the owner has pushed |
| 1. Pilot | About 30 PDFs through download, parsing and embedding | Real numbers for speed, memory and page types; targets confirmed or adjusted |
| 2. Corpus and parsing | Full download, parser comparison, page router | Every page is parsed or marked unreadable |
| 3. Search | Chunking, embedding, hybrid search and reranking comparisons | A setup meets the search targets, or the gap is documented |
| 4. Graph | Nodes, links and revision tracking | Link precision measured on 100 samples |
| 5. Agent | LangGraph flow, follow-ups, citations, limits | Development questions run end to end within the cost target |
| 6. Accounts and uploads | Sign-in, upload endpoint, guardrails | Isolation tests and attack set pass their targets |
| 7. Scale | Recall curve, cluster, failure and load tests | Chosen index settings backed by saved results |
| 8. Fine-tuning and final scores | Tuned reranker, final test run | The owner has confirmed all 300 questions |
| 9. Frontend | Chat, documents, graph, benchmarks and review screens | Main flows tested in a browser |
| 10. Publication | New README, full report, architecture document | Every README number links to a saved result |

Golden questions are drafted in batches from phase 2 onward, so checking can start early.

## 17. Main risks

| Risk | Response |
|---|---|
| NRC blocks or slows automated downloads | Test first in the pilot; download slowly; reduce the number of plants if needed |
| Documents have too few charts and scans | Add older technical reports before the full download |
| 4 GB of GPU memory or 16 GB of RAM is not enough | Load one model at a time; run the cluster separately; drop PaddleOCR-VL if necessary |
| Reranking misses the 1 second target | Fewer candidates, the smaller model, or a compressed version |
| $25 runs out | Hard cap, cached benchmark calls, search tuning without Gemini |
| 200 questions cannot separate close results | Compare on the same questions and publish the uncertainty |

## 18. Additional decisions

Approved on 2026-12-31:

1. **PostgreSQL** stores accounts, chats, jobs, the graph and traces. It runs in Docker.
2. **Published:** the document list and golden questions with short answers. Never the documents or page images.
3. **Parser checks:** Claude drafts them; the project owner verifies a sample of 50 pages.
4. **Hugging Face:** the owner accepted the terms for fermi and FermiBench.
5. **Privacy:** users accept a notice before uploading or asking questions (section 11).
6. **Extra formats:** TXT, Markdown, Excel and CSV.
7. **Python 3.12**, if the pilot confirms that all parsers support it.
8. **API keys** live in `.env`. `.env.example` lists every variable.
9. **Licence:** Apache 2.0.
10. **Tests:** unit, hermetic, regression and red-team tests. All of them run in CI on every pull request (section 15).
