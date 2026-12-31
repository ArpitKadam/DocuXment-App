"""Choose the 300 comparison pages and draw them.

    uv run python evaluation/parsing/sample.py

Seeded, so the same corpus gives the same pages. The kind here only balances the
sample; whoever writes a page's checks records what it really is.
"""

import json
import logging
import random
from collections import Counter
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium

from app.ingestion.pdfplumber_parser import parse_blocks, visible
from app.ingestion.render import render_page
from app.ingestion.score import judge, measure

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PER_KIND = 75
PER_DOCUMENT = 2
TRIED_PER_DOCUMENT = 8
SEED = 20261231


def kind_of(page: pdfplumber.page.Page) -> str | None:
    content = visible(page)
    signals = measure(content)
    status, _ = judge(signals)
    if status == "blank":
        return None
    if status == "unreadable" or signals.image_coverage >= 0.5:
        return "scan"
    blocks = {block.type for block in parse_blocks(content)}
    return "figure" if "figure" in blocks else "table" if "table" in blocks else "text"


def main() -> None:
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    chooser = random.Random(SEED)  # noqa: S311
    paths = sorted((ROOT / "data" / "pdfs").glob("*.pdf"))
    chooser.shuffle(paths)
    chosen: list[dict[str, object]] = []
    count: Counter[str] = Counter()
    for path in paths:
        if all(count[kind] >= PER_KIND for kind in ("text", "table", "figure", "scan")):
            break
        try:
            with pdfplumber.open(path) as document:
                numbers = range(len(document.pages))
                taken = 0
                tried = chooser.sample(numbers, min(TRIED_PER_DOCUMENT, len(numbers)))
                for index in tried:
                    kind = kind_of(document.pages[index])
                    if kind and count[kind] < PER_KIND:
                        count[kind] += 1
                        chosen.append({"kind": kind, "document_id": path.stem, "page": index + 1})
                        taken += 1
                    if taken == PER_DOCUMENT:
                        break
        except Exception as error:  # the files are untrusted; skip any that break
            print(path.stem, type(error).__name__, flush=True)

    chooser.shuffle(chosen)
    images = ROOT / "data" / "evaluation" / "comparison" / "pages"
    images.mkdir(parents=True, exist_ok=True)
    for number, page in enumerate(chosen, start=1):
        page["id"] = f"p{number:03d}"
        with pdfium.PdfDocument(ROOT / "data" / "pdfs" / f"{page['document_id']}.pdf") as pdf:
            render_page(pdf[int(str(page["page"])) - 1], images / f"{page['id']}.png")
    target = HERE / "comparison_pages.json"
    target.write_text(json.dumps(chosen, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(dict(count), len(chosen))


if __name__ == "__main__":
    main()
