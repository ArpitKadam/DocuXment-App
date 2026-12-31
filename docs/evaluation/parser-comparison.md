# Parser comparison

Which parser reads the pages of this corpus correctly? pdfplumber, Docling, MinerU (`basic`) and Gemini were run on the same 300 pages and scored with 1,525 factual checks.

**Status: provisional until the owner has checked a sample of 50 pages.**

## Results

Share of checks passed. The range is a 95% interval, resampling whole pages.

| Parser | All 300 pages | 95% range | Text (163) | Table (66) | Scan (68) | Median s/page | Peak RAM | Peak GPU |
|---|---|---|---|---|---|---|---|---|
| Docling | **98.2%** | 97.1 to 99.1 | 99.4% | 97.4% | 96.5% | 0.99 | 2.3 GB | 2.2 GB |
| MinerU `basic` | 95.1% | 93.4 to 96.7 | 97.8% | 95.7% | 89.9% | 1.06 | 3.1 GB | 2.6 GB |
| pdfplumber | 92.7% | 90.6 to 94.6 | 96.2% | 92.5% | 86.5% | 0.41 | 0.1 GB | none |
| Gemini 3.5 Flash-Lite | 90.0% | 86.7 to 93.4 | 91.7% | 79.8% | 96.0% | 3.52 | (remote) | (remote) |

| Kind of check | Docling | MinerU | pdfplumber | Gemini |
|---|---|---|---|---|
| Phrase is present | 98.9% | 95.3% | 93.3% | 92.7% |
| Reading order | 98.8% | 97.1% | 97.6% | 93.5% |
| Values share a table row | 97.9% | 94.7% | 91.6% | 76.8% |
| Value is in the right table column | 90.6% | 88.5% | 76.0% | 80.2% |

## Gemini refuses some pages

Gemini blocked 27 of the 300 pages (9%) with its `recitation` (copyright) filter: 13 text, 12 table and 2 scan pages. Those pages count as failed. On the 273 it answered, it was the most accurate:

| 273 pages Gemini answered | Gemini | Docling | MinerU | pdfplumber |
|---|---|---|---|---|
| Checks passed | 99.1% | 98.3% | 95.2% | 92.5% |

A parser that refuses one page in eleven cannot be the only parser. The refusals were not worked around.

## Cost

The 273 answered pages cost $0.66, about $2.40 per 1,000 pages, or roughly $94 for the whole corpus, which is more than the project's $25 budget. The local parsers cost nothing.

The spend record shows $2.41 for this task. The other $1.75 is worst-case charges for 38 failed calls, whose real cost is unknown and probably far lower. Most were recorded before a bug was fixed: an image's bytes were counted as tokens, about 100 times too many.

## What this does not show

- **Figures.** Only 3 sampled pages had a chart or drawing as a main part. The first sample picked "figure" pages that were mostly logos, and a second search of about 100 candidates found only 2 more. Real figures are rare in this corpus, so no parser is judged on them.
- **Pages without a text layer.** Only 4 of the "scan" pages had none; the rest are scans that already carry OCR text, which pdfplumber can read. On those 4 pages: Gemini 76%, MinerU 71%, Docling 52%, pdfplumber 0%. Four pages are too few to rank parsers.
- **Checks are not a full transcription.** A page can pass every check and still contain errors.
- **Who wrote the checks.** Claude wrote them from the page images, without seeing parser output. Four checks on two pages were passed by no parser; both were re-read against the images and are correct.
- PaddleOCR-VL was [dropped as too slow](parsing-cost.md#paddleocr-vl-is-dropped) and is not compared.

## Method

- Pages: [`comparison_pages.json`](../../evaluation/parsing/comparison_pages.json), seeded random documents, at most two pages from each. The kind in the tables is what the checker saw on the page, not the pre-sort.
- Checks: a phrase is present; one phrase comes before another; values share a table row; a value is in a table column. Matching ignores case and spacing. The check file quotes the documents, so it stays in `data/` and is not published.
- Same laptop as the [cost measurement](parsing-cost.md), one local parser at a time. Gemini ran alongside them, so its times include a busy machine.

Saved data: [`evaluation/parsing/results/compare/`](../../evaluation/parsing/results/compare/).

```sh
uv run python evaluation/parsing/sample.py
uv run python evaluation/parsing/run.py --compare pdfplumber docling mineru-basic
GEMINI_SPEND_CAP_USD=3 uv run python evaluation/parsing/gemini_run.py
uv run python evaluation/parsing/score.py
uv run python evaluation/parsing/make_review.py
```
