"""Run every page's checks against every parser's output.

uv run python evaluation/parsing/score.py
"""

import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.document import Block
from app.ingestion.adapters import from_docling, from_mineru
from parsing.checks import passes, valid

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DATA = ROOT / "data" / "evaluation" / "comparison"
KINDS = ("text", "table", "figure", "scan")
RESAMPLES = 2000


def from_pdfplumber(native: dict[str, Any]) -> list[Block]:
    return [Block.model_validate(block) for block in native["blocks"]]


def from_gemini(native: dict[str, Any]) -> list[Block]:
    """Gemini gives no positions; the checks do not use them."""
    blocks = []
    for block in native["blocks"]:
        rows = block.get("rows") if block["type"] == "table" else None
        text = "\n".join(" | ".join(row) for row in rows) if rows else block.get("text", "")
        blocks.append(Block(type=block["type"], bbox=(0, 0, 0, 0), text=text, rows=rows))
    return blocks


PARSERS: dict[str, Callable[[dict[str, Any]], list[Block]]] = {
    "pdfplumber": from_pdfplumber,
    "docling": from_docling,
    "mineru-basic": from_mineru,
    "gemini": from_gemini,
}


def interval(pages: list[tuple[int, int]]) -> list[float]:
    """95% range of the pass rate, resampling whole pages (their checks go together)."""
    chooser = random.Random(0)  # noqa: S311
    rates = []
    for _ in range(RESAMPLES):
        drawn = chooser.choices(pages, k=len(pages))
        rates.append(sum(p for p, _ in drawn) / sum(t for _, t in drawn))
    rates.sort()
    return [round(100 * rates[int(q * RESAMPLES)], 1) for q in (0.025, 0.975)]


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    def rate(chosen: list[dict[str, Any]]) -> dict[str, Any]:
        pages = [(sum(r["passed"]), len(r["passed"])) for r in chosen]
        passed, total = sum(p for p, _ in pages), sum(t for _, t in pages)
        return {
            "pages": len(pages),
            "checks": total,
            "passed": passed,
            "percent": round(100 * passed / total, 1) if total else None,
            "interval_95": interval(pages) if total else None,
        }

    by_type: dict[str, list[int]] = {}
    for result in results:
        for check_type, passed in zip(result["types"], result["passed"], strict=True):
            by_type.setdefault(check_type, []).append(passed)
    return {
        "all": rate(results),
        "by_kind": {kind: rate([r for r in results if r["kind"] == kind]) for kind in KINDS},
        "by_check": {
            name: round(100 * sum(values) / len(values), 1) for name, values in by_type.items()
        },
        "pages_without_output": sum(not r["output"] for r in results),
        "pages_with_output": rate([r for r in results if r["output"]]),
        # Pages the fast parser gives up on: what the router must send elsewhere.
        "no_text_layer": rate([r for r in results if r["no_text_layer"]]),
    }


def main() -> None:
    sample = json.loads((HERE / "comparison_pages.json").read_text(encoding="utf-8"))
    # Quotes the documents, so it lives in data/ and is never committed.
    checks = json.loads((DATA / "checks.json").read_text(encoding="utf-8"))
    scores = {}
    for parser, adapt in PARSERS.items():
        results = []
        for page in sample:
            entry = checks[page["id"]]
            usable = [check for check in entry["checks"] if valid(check)]
            path = DATA / parser / f"{page['document_id']}_{page['page']:04d}.json"
            blocks: list[Block] = []
            output = path.is_file()
            if output:
                try:
                    blocks = adapt(json.loads(path.read_text(encoding="utf-8")))
                except (ValueError, KeyError, TypeError, IndexError) as error:
                    print(parser, page["id"], type(error).__name__)
                    output = False
            fast = DATA / "pdfplumber" / path.name
            status = json.loads(fast.read_text(encoding="utf-8"))["status"]
            results.append(
                {
                    "no_text_layer": status == "unreadable",
                    "kind": entry["kind"],
                    "types": [check["type"] for check in usable],
                    "passed": [int(passes(check, blocks)) for check in usable],
                    "output": output,
                }
            )
        scores[parser] = summarise(results)
        print(parser, scores[parser]["all"])
    target = HERE / "results" / "compare" / "scores.json"
    target.write_text(json.dumps(scores, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
