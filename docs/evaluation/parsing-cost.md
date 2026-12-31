# What each parser costs

Speed, memory and failures of the local parsers on the same 40 pages. How well each one reads a page is a separate question, answered by the parser comparison (Task 10).

## Results

| Parser | Pages parsed | Median s/page | Mean s/page | Worst s/page | Model load | Peak RAM | Peak GPU | Hours per 1,000 pages |
|---|---|---|---|---|---|---|---|---|
| pdfplumber 0.11.11 | 40 of 40 | 0.27 | 0.39 | 1.4 | 0.7 s | 0.1 GB | none | 0.1 |
| Docling 2.159.2 | 40 of 40 | 1.02 | 1.61 | 7.9 | 66 s | 2.2 GB | 1.9 GB | 0.4 |
| MinerU 4.5.8, `basic` | 40 of 40 | 0.80 | 1.77 | 10.2 | 0.9 s | 3.7 GB | 3.6 GB | 0.5 |
| MinerU 4.5.8, `standard` | **23 of 40** | 0.89 | 4.90 | 42.8 | 1.5 s | 3.3 GB | 3.6 GB | not usable |
| PaddleOCR-VL 1.8 | 40 of 40 | 52.2 | 62.9 | 358 | 28 s | 6.4 GB | 3.7 GB | 17.5 |

Saved summaries: [`evaluation/parsing/results/`](../../evaluation/parsing/results/).

## What this means

- **MinerU `standard` does not fit a 4 GB card.** It runs out of GPU memory part way through and its GPU session does not recover, so later pages fail too. It failed on 17 pages in two separate runs. Its times cover only the pages that finished.
- **PaddleOCR-VL runs, but is about 50 times slower than Docling** at the median and takes the most memory. It is only realistic for a small share of hard pages.
- Docling and MinerU `basic` are close enough in speed that reading quality should decide between them.
- `pdfplumber` reads the text layer only, so "parsed" does not mean it got text: it marks scanned and garbled pages unreadable.

## PaddleOCR-VL is dropped

The owner dropped PaddleOCR-VL on 2026-12-31: it is too slow for this project and for production. It is left out of the parser comparison and will not be used by the page router.

| Evidence, same 40 pages and same laptop | PaddleOCR-VL | Docling | MinerU `basic` |
|---|---|---|---|
| Median seconds per page | 52.2 | 1.02 | 0.80 |
| Worst page | 358 s | 7.9 s | 10.2 s |
| Hours per 1,000 pages | 17.5 | 0.4 | 0.5 |
| Peak RAM, of 16 GB | 6.4 GB | 2.2 GB | 3.7 GB |
| Peak GPU memory, of 4 GB | 3.7 GB | 1.9 GB | 3.6 GB |

Projected to the whole corpus (about 39,000 pages), it would need about 28 hours for only the 4% of pages with no usable text, and weeks for every page.

Its reading quality was **not** compared: the 300-page run was stopped after a few pages, at about 44 s a page. It may read difficult scans better than the parsers kept. These times are for PaddlePaddle on a 4 GB laptop card; a larger GPU or another serving engine could be much faster.

## How it was measured

- Laptop: Ryzen 7 7435HS, 16 GB RAM, RTX 3050 Laptop with 4 GB, Windows 11. One run of each parser, one parser at a time.
- Pages: [`sample_pages.json`](../../evaluation/parsing/sample_pages.json), 40 pages from 22 documents, chosen to include tables, scans, figures, landscape pages and broken text layers. It is a stress mix, not the corpus average, so whole-corpus times will differ.
- Each parser runs as its own program. Time per page excludes model loading and downloads.
- RAM is the peak resident memory of the process tree, sampled twice a second. GPU is the rise in total GPU memory over what was in use before the run.
- Docling runs layout, table and OCR models. PaddleOCR-VL runs inside PaddlePaddle, without a separate llama.cpp server.

## Run it again

```sh
uv sync --project backend/parsers/docling
uv sync --project backend/parsers/mineru
uv sync --project backend/parsers/paddle
uv run python evaluation/parsing/run.py pdfplumber docling mineru mineru-basic paddle
```

The pilot PDFs must be in `data/pdfs`. The environments and models take about 10 GB of disk. MinerU's models are fetched first with `mineru-kit models download --tier standard --small-backend onnx --vlm-engine llama-cpp`; the others download on first use. Models go to `data/models/`.
