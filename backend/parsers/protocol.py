"""What every parser worker does: load once, then answer for one page at a time.

Run as `python worker.py job.json results.jsonl`. Standard library only, because
each worker has its own environment.
"""

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

# Returns: parse(pdf_path, page_number) -> JSON-ready output, device, library versions.
Setup = Callable[[], tuple[Callable[[str, int], Any], str, dict[str, str]]]

MODELS = Path(__file__).resolve().parents[2] / "data" / "models"


def serve(setup: Setup) -> None:
    job_path, results_path = sys.argv[1:3]
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    with Path(results_path).open("a", encoding="utf-8") as results:

        def emit(**line: Any) -> None:
            results.write(json.dumps(line) + "\n")
            results.flush()

        started = time.monotonic()
        parse, device, versions = setup()
        emit(type="ready", load_seconds=_since(started), device=device, versions=versions)

        for page in job["pages"]:
            key = {"type": "page", "document_id": page["document_id"], "page": page["page"]}
            started = time.monotonic()
            try:
                native = parse(page["pdf"], page["page"])
                emit(**key, seconds=_since(started), native=native)
            except Exception as error:  # a failed page is a result, not the end of the run
                message = f"{type(error).__name__}: {error}"[:300]
                emit(**key, seconds=_since(started), error=message)


def _since(started: float) -> float:
    return round(time.monotonic() - started, 3)
