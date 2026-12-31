# Corpus

The full download of the [approved plan](pilot-report.md), run on 2026-12-31.

| Measure | Result |
|---|---|
| Documents listed | 2,061 |
| Downloaded | 2,061 |
| Missing | 0 |
| Of which from 2000 | 144 |
| Size on disk | 1.66 GB |

The pilot plan estimated 1,917 documents from 2019 to 2025 plus about 150 from 2000, and about 2.4 GB. 9 pilot documents outside this list are also kept. Every file in the manifest (2,070) matched its recorded SHA-256.

The 2000 documents are up to five inspection reports, event reports and amendments for each site's first unit, taken oldest first, so they come from early in the year. Page counts will be measured during the full parse (Task 11).

The run was not timed: it was stopped once when the laptop ran low on memory, and continued from the files already saved.

Saved data: [`download.json`](../../evaluation/corpus/results/download.json). The documents stay in `data/`, which is never committed. Run again with `uv run python -m app.ingestion.corpus`; it needs `ADAMS_PRIMARY_KEY`.
