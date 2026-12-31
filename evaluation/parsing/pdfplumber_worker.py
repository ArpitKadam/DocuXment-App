"""The fast parser behind the same worker protocol, as the baseline."""

import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "parsers"))
from protocol import serve


def setup() -> Any:
    import pdfplumber

    from app.ingestion.pdfplumber_parser import parse_blocks, visible
    from app.ingestion.score import judge, measure

    def parse(pdf: str, page: int) -> Any:
        with pdfplumber.open(pdf) as document:
            content = visible(document.pages[page - 1])
            status, reason = judge(measure(content))
            blocks = parse_blocks(content) if status == "ok" else []
        return {"status": status, "reason": reason, "blocks": [b.model_dump() for b in blocks]}

    return parse, "cpu", {"pdfplumber": version("pdfplumber")}


if __name__ == "__main__":
    serve(setup)
