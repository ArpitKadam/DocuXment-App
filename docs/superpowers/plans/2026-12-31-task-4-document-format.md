# Task 4 plan: shared document format and fast parser

**Goal:** one output format for every parser, page images, a quick page score, and a pdfplumber baseline.

**Done when:** every pilot page has blocks or is marked unreadable, positions line up with the page image, and parser snapshots are in CI.

## What the pilot pages look like (561 pages)

- 47 are scans with a hidden OCR text layer; 12 are scans with no text.
- One letter has pages with 76% unmapped characters.
- 13 are rotated; 27 have a crop box or media box that does not start at the origin.

## Decisions

- Block positions are fractions of the page as displayed, so they do not depend on image resolution.
- Reading order is the order of the block list.
- A page is `ok`, `blank` or `unreadable`. Unreadable pages carry no blocks, so garbled text is never indexed.
- A scan with a text layer is `ok`; its image coverage is recorded so the router (Task 11) can send it to a heavier parser.
- Page images are PNG at 150 DPI, capped at 25 million pixels.
- A parser failure marks the page or document; it does not stop the run.
- Columns are not detected. The heavier parsers (Task 5) handle layout.

## Files

| File | Purpose |
|---|---|
| `core/document.py` | `ParsedDocument`, `Page`, `Block`, `Signals` |
| `ingestion/score.py` | Page signals and the readable decision |
| `ingestion/pdfplumber_parser.py` | Text, heading, table and figure blocks |
| `ingestion/render.py` | Page images |
| `ingestion/parse.py` | Parse the downloaded files: `uv run python -m app.ingestion.parse` |

## Tests, written first

| Group | Cases |
|---|---|
| Unit | Readable decision: blank, no text layer, garbled, scan with text, normal |
| Hermetic | Block types; positions match the rendered image, including rotated and offset pages; unreadable and blank pages; a second run skips finished documents |
| Regression | A generated document parses to a saved result |
| Red team | Huge page size, broken and truncated files, too many pages |

## Steps

- [x] Test PDF generator and failing tests.
- [x] Models, score, render, parser, command.
- [x] Parse the 32 pilot documents; check alignment on every page and look at some overlays.
- [x] Update docs, open the pull request.

## Result

32 documents, 561 pages: 538 `ok`, 12 `unreadable` (no text layer), 11 `unreadable` (garbled). No `ok` page is without blocks. On born-digital pages the boxes cover all the ink on the median page; at 150 DPI, ink reaches at most 1 pixel past a text box in 99% of cases.

Parsing and rendering took 6 minutes 23 seconds, about 1.5 pages a second on one core. That would be hours for the full corpus, so Task 9 or 11 should run documents in parallel.

Seen, for later tasks:

- Tables with only some ruling lines (technical specifications) are read as text across columns. The heavier parsers need to handle these.
- At least one document has text hidden under an image (Task 25).
