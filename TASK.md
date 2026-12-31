# DocuXment task backlog

Design: [docs/design/2026-12-31-production-rag-design.md](docs/design/2026-12-31-production-rag-design.md)

**How this works:** one task at a time, delivered on feature branches through pull requests that are merged once every check passes. After each task, work stops. The next task starts only after "Go for Task n".

**Status:** Tasks 1 to 9 done. Task 10: results saved, waiting for the owner's 50-page check.

## Every task must

1. Start with failing tests for new behavior, then make them pass.
2. Include the test types that apply:
   - **Unit:** logic on its own
   - **Hermetic:** anything that touches a database, file or service
   - **Regression:** saved results and every fixed bug
   - **Red team:** anything that accepts outside content or controls access
3. Run all tests without internet, API keys, a GPU or model downloads.
4. Pass **every test in CI on the pull request** before it is merged.
5. Update `docs/ARCHITECTURE.md` if the structure changed.

Benchmarks that need real models or paid Gemini calls are started by hand and save their results. CI checks against those saved results.

## Needed from the project owner

| What | Needed before |
|---|---|
| Turn on the GitHub rule that requires the `all-checks` CI job | Now |
| Approve the plant sites, and adjust targets if needed (once only) | End of Task 8 |
| Verify parser checks for 50 pages | During Task 10 |
| Verify 300 golden questions, in batches | From Task 12; finished before Task 31 |
| Check 100 random graph links | During Task 18 |
| Grade 50 answers | During Task 31 |

## Phase 0: clean start

- [x] **Task 1. Remove the old project.** Delete the old code and data, update `.gitignore`, add the Apache 2.0 licence and a short temporary README.
  *Done when:* only the new files remain, a secret scan is clean, and the clean history is pushed.
- [x] **Task 2. Project skeleton, tests and CI.** Python 3.12 with uv, settings, PostgreSQL and Qdrant in Docker, a health endpoint, the four test groups, blocked internet access in tests, and GitHub Actions.
  *Done when:* CI is green on a pull request, a deliberate outside connection fails its test, and `/api/health` reports both databases as working.

## Phase 1: pilot

- [x] **Task 3. ADAMS downloader.** Search, manifest, and slow, resumable downloads for about 30 varied PDFs.
  *Done when:* a second run downloads nothing new, and an interrupted run continues correctly.
- [x] **Task 4. Shared document format and fast parser.** Page images, page scoring, and pdfplumber output with positions.
  *Done when:* every pilot page has blocks or is marked unreadable, text positions line up with the page image, and parser snapshots are in CI.
- [x] **Task 5. Heavy parsers.** Docling, MinerU and PaddleOCR-VL, each in its own environment.
  *Done when:* speed, peak memory and failures are recorded for each parser on the same pages.
- [x] **Task 6. Local model check.** Three embedding models, fermi and three rerankers on this laptop, plus memory use of a three-node Qdrant cluster.
  *Done when:* speed and peak memory are recorded for each, and anything that does not fit is identified.
- [x] **Task 7. Gemini client.** Spend cap, saved responses, retries, and a check that JSON output, tool use and streaming work together on the chosen model.
  *Done when:* tests prove that no call is sent once the cap is reached. Expected spend: under $0.10.
- [x] **Task 8. Pilot report.** Measured numbers replace estimates. Propose plant sites and any target changes.
  *Done when:* the owner approves both. **Targets are locked after this task.**

## Phase 2: corpus and parsing

- [x] **Task 9. Full download.** The approved plants and linked guidance.
  *Done when:* every manifest entry is downloaded or has a recorded reason why not.
- [ ] **Task 10. Parser comparison.** 300 pages with about five factual checks each, run through three local parsers and Gemini (the owner dropped PaddleOCR-VL as too slow).
  *Done when:* results by page type are saved, and the 50-page owner check is complete.
  Notes (2027-01-01):
  - Waiting for the owner to check `data/evaluation/comparison/review.html`. Results stay provisional until then.
  - The check file quotes names and phone numbers from documents, so it stays in `data/` and is not published.
  - Charts are rare in the corpus and the golden set needs 30 chart or figure questions, so 40 NUREG research reports were added to the corpus.
- [ ] **Task 11. Page router and full parse.** Choose a parser for each page and retry on poor output.
  *Done when:* every corpus page is parsed or marked unreadable.
- [ ] **Task 12. Review page and first questions.** A plain local page to approve, fix or reject golden questions, plus the first batch.
  *Done when:* the owner can finish a review session and the decisions are saved. Later batches follow alongside other tasks.

## Phase 3: search

- [ ] **Task 13. Chunking.** Four methods from the same parsed documents.
  *Done when:* tests show that tables stay whole and every chunk traces back to its page.
- [ ] **Task 14. Indexing and hybrid search.** Dense and keyword vectors, filters and rank fusion in Qdrant.
  *Done when:* exact IDs and plain-language questions both find the right page in tests.
- [ ] **Task 15. Reranking.** Three local models behind one interface.
  *Done when:* each can be switched by configuration, with its speed recorded.
- [ ] **Task 16. Search experiments.** One stage at a time on tuning questions and FermiBench.
  *Done when:* a default is chosen by the written rule, results and uncertainty are saved, and CI fails if search quality drops on the fixed test collection.

## Phase 4: knowledge graph

- [ ] **Task 17. Build the graph.** Extract nodes and links from metadata, NRC spreadsheets and ID patterns.
  *Done when:* every link points to its source document and page.
- [ ] **Task 18. Revisions and quality.** Track superseded documents and measure link precision.
  *Done when:* precision on 100 links is published, and current guidance ranks above outdated guidance.

## Phase 5: agent

- [ ] **Task 19. Single-question flow.** LangGraph plan, search, evidence check and answer. Starts the red-team set with instructions hidden in retrieved text.
  *Done when:* a multi-step question completes with citations, within its limits, and a hijacked stand-in model cannot exceed its permissions.
- [ ] **Task 20. Conversations.** Follow-up rewriting and saved chats.
  *Done when:* follow-ups work after a restart.
- [ ] **Task 21. Answer checks and failure handling.** Verify citations, numbers and IDs; handle Gemini failures and a spent budget.
  *Done when:* tests cover each failure and no unsupported citation reaches the user.
- [ ] **Task 22. Answer evaluation.** Grading, plus development runs against a plain one-search pipeline.
  *Done when:* results show whether the agent, graph, several queries and domain routing are worth their cost.

## Phase 6: accounts and uploads

- [ ] **Task 23. Accounts and agreement.** Sign-in, admin role, usage limits and the notice users must accept.
  *Done when:* the API refuses uploads and questions until the current notice is accepted, and tests cannot reach another user's data.
- [ ] **Task 24. Uploads.** Background parsing for all approved file formats, isolated by user.
  *Done when:* each format can be uploaded, searched, cited and deleted.
- [ ] **Task 25. File and link safety.** Isolated parsing, limits, safe link fetching and hidden-text detection.
  *Done when:* tests block private addresses, redirects to them, disguised files and oversized archives.
- [ ] **Task 26. Full red-team check.** About 60 attacks and 60 harmless lookalikes, plus one live run against Gemini that is saved for replay.
  *Done when:* there are zero cross-user leaks, under 5% of live attacks succeed, results are published, and the whole set runs on every pull request.

## Phase 7: scale

- [ ] **Task 27. Recall vs throughput.** Index settings and compression, compared with exact search on both datasets.
  *Done when:* the curve is plotted and the chosen point is explained by saved data.
- [ ] **Task 28. Cluster and failures.** Shards, copies, a restarted node and a permanently lost node.
  *Done when:* errors, recovery time and recall are recorded for each case.
- [ ] **Task 29. Load tests.** Search under increasing traffic, without Gemini.
  *Done when:* the highest load that still meets the speed target is known.

## Phase 8: fine-tuning and final scores

- [ ] **Task 30. Fine-tune the reranker.** Train on documents outside the golden set.
  *Done when:* it is compared with the original on tuning questions, whether it wins or loses.
- [ ] **Task 31. Final test.** One run on the 200 test questions, for the full agent and the plain pipeline.
  *Starts only after the owner confirms all 300 questions.*
  *Done when:* every target is reported as met or missed.

## Phase 9: frontend

- [ ] **Task 32. Visual direction.** Mockups for the owner to choose from.
- [ ] **Task 33. Chat.** Streaming answers, citations, highlighted source pages and the "how I found this" panel. Adds frontend tests to CI.
- [ ] **Task 34. Sign-in, agreement and documents.** Includes upload progress and safety warnings.
- [ ] **Task 35. Graph and benchmarks.** Both use real saved data.
- [ ] **Task 36. Review screen and quality pass.** Accessibility, small screens, and loading, empty and error states.
  *Phase done when:* the main flows pass browser tests in CI.

## Phase 10: publication

- [ ] **Task 37. README and report.** Results, method, failed experiments and limits.
  *Done when:* every number links to a saved result.
- [ ] **Task 38. Final audit.** Security review, unused code removal, and a clean install from the README.
  *Done when:* a fresh clone runs by following the README alone.
