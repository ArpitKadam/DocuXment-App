# Pilot report

The pilot put 32 documents (561 pages) through download, parsing and embedding. This report replaces the design's estimates with what was measured, and proposes the plant sites and targets.

**Status: waiting for the owner's approval. Targets are locked once approved.**

## Decisions to approve

1. **The ten plant sites below**, 2019 to 2025, plus NRC guidance: 1,917 documents, about 39,000 pages.
2. **About 150 extra documents from 2000**, for older layouts and scans.
3. **No target changes.**
4. **MinerU runs on its `basic` tier only**, and PaddleOCR-VL is kept for the parser comparison but expected to lose on speed.

## Plant sites

Counted by searching ADAMS on 2026-12-31; nothing was downloaded. Inspection reports, event reports, licence amendments and safety evaluations, with a report that covers several units counted once.

| Site | Reactor type | Owner or operator | Documents | Pages counted |
|---|---|---|---|---|
| Arkansas Nuclear One | PWR (B&W and CE) | Entergy | 154 | 2,441 |
| Brunswick | BWR-4 | Duke Energy | 126 | 2,163 |
| Columbia | BWR-5 | Energy Northwest | 122 | 1,583 |
| Davis-Besse | PWR (B&W) | Vistra | 119 | 1,515 |
| Diablo Canyon | PWR (Westinghouse) | PG&E | 120 | 1,519 |
| LaSalle | BWR-5 | Constellation | 164 | 3,722 |
| Palo Verde | PWR (CE System 80) | Arizona Public Service | 148 | 1,939 |
| South Texas | PWR (Westinghouse) | STP Nuclear Operating Co. | 128 | 1,532 |
| Vogtle | PWR (Westinghouse, AP1000) | Southern Nuclear | 311 | 5,754 |
| Watts Bar | PWR (Westinghouse, ice condenser) | TVA | 191 | 3,181 |
| Guidance (not a site) | | NRC | 334 | 6,107 |

Reactor types and owners are from general knowledge, not from the search. The mix has four reactor vendors' designs and ten operators, but no BWR-6 or older BWR-2 or 3. Inspection findings per site were not counted, so that part of the selection rule rests on report numbers only.

By type: 777 inspection reports, 329 amendments, 261 regulatory guides, 254 safety evaluations, 223 event reports, 73 notices and issue summaries.

ADAMS gives no page count for 426 of these documents. The listed pages total 31,456; filling the gaps with each type's average gives about 39,000.

## What the pilot measured

| Pages | Result |
|---|---|
| Readable text layer | 538 of 561 (96%) |
| No text layer | 12 |
| Garbled text layer | 11 |
| With a table | 87 (16%) |
| With a figure | 42 (7.5%) |
| Text per readable page | 2,124 characters |

All 23 unreadable pages came from documents dated 2020 and 2022. The 44 pages from 2000 were all readable, so old age does not by itself mean a scan.

## Projections for the full corpus

Each is a measured rate multiplied by 39,000 pages. Chunk counts depend on the chunking method (Task 13), so treat those rows as rough.

| Step | Projection | Measured rate |
|---|---|---|
| PDFs on disk | 2.4 GB | 1.2 MB per document |
| Page images on disk | 14 GB (488 GB free) | 0.36 MB per page |
| Fast parse with page images | 7 hours | 1.5 pages/s |
| Docling on a fifth of pages | 3.5 hours | 1.6 s/page |
| MinerU `basic` on a fifth of pages | 4 hours | 1.8 s/page |
| PaddleOCR-VL on the unreadable 4% | 28 hours | 63 s/page |
| Chunks | about 65,000 | 1.7 per page at 1,500 characters |
| Embedding, Granite small | 10 minutes | 114 chunks/s |
| Embedding, Qwen3 0.6B | 1.3 hours | 14 chunks/s |
| Embedding, Nemotron 1B | 1.7 hours | 10.5 chunks/s |
| Keyword vectors, fermi | 33 minutes | 33 chunks/s |

The "fifth of pages" is an assumption about what the router will send to a heavy parser: unreadable pages plus most pages with tables or figures.

## Targets: keep all of them

| Target | What the pilot showed |
|---|---|
| Search with reranking under 1 s (p95) | Reachable, but tight. Reranking 30 chunks takes 0.50 s median with Ettin 150M, 1.05 s with Ettin 400M, 2.29 s with Qwen3. Fewer candidates will be needed for the larger two |
| First words under 6 s (p95) | A tiny request took 0.84 s. Real requests are much larger; no evidence against the target |
| Gemini cost under $0.02 a question | At 25,000 input and 1,500 output tokens a question would cost $0.011. That token count is an estimate until the agent exists |
| Quality targets | Nothing measured yet, so nothing to change them with |

## Budget

$0.0002 of $25 is spent. The design's table stands: token prices are unchanged ($0.30 input, $2.50 output per million), and no measurement yet contradicts its per-run estimates.

## Other results from the pilot

- ADAMS did not block or throttle the downloads or searches.
- Every parser and model ran on Python 3.12, so that choice is confirmed.
- Speed and memory: [parsers](parsing-cost.md), [local models and Qdrant cluster](local-models.md), [Gemini](gemini-check.md).

Saved data: [`evaluation/pilot/results/`](../../evaluation/pilot/results/). Run again with `uv run python evaluation/pilot/corpus_size.py` and `uv run python evaluation/pilot/pilot_pages.py`.
