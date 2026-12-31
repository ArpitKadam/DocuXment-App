# Task 3 plan: ADAMS downloader

**Goal:** search ADAMS, keep a manifest, and download about 30 varied PDFs slowly and resumably.

**Done when:** a second run downloads nothing new, and an interrupted run continues correctly.

## What the live API does (probed 2026-12-31)

The [developer guide](https://adams-search.nrc.gov/assets/APS-API-Guide.pdf) leaves several points open.

- `POST https://adams-api.nrc.gov/aps/api/search`, key in the `Ocp-Apim-Subscription-Key` header.
- 100 results per page. `size` and `take` are ignored; page with `skip`.
- `sortDirection` is ignored: results come oldest first.
- `equals` on `DocumentType` is loose ("Safety Evaluation" also returns "Safety Evaluation Report"), so the exact type is checked again here.
- PDFs are at `https://www.nrc.gov/docs/...` and need no key. A missing file answers 301 to an HTML page.
- No rate limit is documented. We send about one request per second.

## Decisions

- The manifest is a JSON file, `data/manifest.json`. Document records move into PostgreSQL when something needs to query them.
- A file is written to `*.part` and renamed only once it is complete and starts with `%PDF-`. A half-downloaded file is restarted, not resumed by byte range.
- Only `https://www.nrc.gov/docs/*.pdf` is fetched, redirects are not followed, and the key is sent to the search API only.
- Retried: connection errors and HTTP 408, 429, 500, 502, 503, 504. Anything else is recorded in the manifest and tried again on the next run.
- Five failures in a row stop the run, so a block is not hammered.
- The API has no revision field. Report numbers are kept; revisions are worked out in Task 18.

## Files

| File | Purpose |
|---|---|
| `ingestion/adams.py` | `Document`, `AdamsSearch.find`, retries |
| `ingestion/download.py` | `download_all`, the manifest, URL and file checks |
| `ingestion/pilot.py` | The pilot queries and the command line entry |

## Tests, written first

| Group | Cases |
|---|---|
| Unit | Request shape; null fields; paging; exact type; retry, `Retry-After`, give up |
| Hermetic | Download and manifest; second run fetches nothing; interrupted mid-file and mid-run; failure recorded; stop after five |
| Regression | A saved response gives the same manifest fields; a 301 counts as not found |
| Red team | Hostile URLs and accession numbers, redirects, non-PDF and oversized files, key never sent to the file host or written to disk or logs |

## Steps

- [x] Tests, failing.
- [x] `adams.py`, then `download.py`, then `pilot.py`.
- [x] Run the pilot twice against ADAMS and record the result.
- [x] Update `README.md`, `docs/ARCHITECTURE.md`, `TASK.md`; open the pull request.

## Result

32 documents, 38 MB. A second run downloaded nothing. A real run killed after 6 files resumed and fetched the other 26, with no `.part` files and every hash matching. Two plant and year combinations had no event reports, so those two queries search all plants.
