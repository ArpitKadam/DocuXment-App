"""Run parsers over the fixed sample pages and save what each one cost.

    uv run python evaluation/parsing/run.py pdfplumber docling
    uv run python evaluation/parsing/run.py --compare docling

With --compare it runs the 300 comparison pages, and continues a stopped run.

Native output goes to data/evaluation/parsing/ (not committed); the summary of
speed, memory and failures goes to evaluation/parsing/results/.
"""

import json
import os
import sys
from pathlib import Path
from unittest import mock

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parsing.measure import measure

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
# Model loading and the first downloads are inside this.
TIMEOUT_SECONDS = 3 * 60 * 60
# Other ways to run a parser: (its folder, environment settings).
VARIANTS = {"mineru-basic": ("mineru", {"MINERU_TIER": "basic"})}


def command(parser: str) -> list[str]:
    if parser == "pdfplumber":
        return [sys.executable, str(HERE / "pdfplumber_worker.py")]
    folder = ROOT / "backend" / "parsers" / parser
    python = folder / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    return [str(python), str(folder / "worker.py")]


def main(arguments: list[str]) -> None:
    compare = "--compare" in arguments
    parsers = [name for name in arguments if name != "--compare"]
    name = "comparison_pages.json" if compare else "sample_pages.json"
    results = HERE / "results" / "compare" if compare else HERE / "results"
    output = ROOT / "data" / "evaluation" / ("comparison" if compare else "parsing")
    sample = json.loads((HERE / name).read_text(encoding="utf-8"))
    pdfs = ROOT / "data" / "pdfs"
    pages = [{**page, "pdf": str(pdfs / f"{page['document_id']}.pdf")} for page in sample]
    results.mkdir(parents=True, exist_ok=True)
    for parser in parsers:
        free = round(psutil.virtual_memory().available / 1024**3, 1)
        out = output / parser
        folder, settings = VARIANTS.get(parser, (parser, {}))
        with mock.patch.dict(os.environ, settings):
            timeout = TIMEOUT_SECONDS * (2 if compare else 1)
            summary = measure(command(folder), pages, out, timeout=timeout, resume=compare)
        summary = {"parser": parser, "free_ram_gb_before": free, **summary}
        target = results / f"{parser}.json"
        target.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        shown = {k: v for k, v in summary.items() if k != "failures"}
        print(json.dumps(shown), f"failures: {len(summary['failures'])}")


if __name__ == "__main__":
    main(sys.argv[1:])
