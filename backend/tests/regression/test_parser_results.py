"""Every saved parser measurement must cover the same fixed sample pages."""

import json
from pathlib import Path

PARSING = Path(__file__).resolve().parents[3] / "evaluation" / "parsing"


def test_each_parser_was_measured_on_the_whole_sample() -> None:
    sample = json.loads((PARSING / "sample_pages.json").read_text(encoding="utf-8"))
    wanted = {(page["document_id"], page["page"]) for page in sample}
    results = sorted((PARSING / "results").glob("*.json"))

    assert {path.stem for path in results} >= {"pdfplumber", "docling", "mineru", "paddle"}
    for path in results:
        summary = json.loads(path.read_text(encoding="utf-8"))
        failed = {(f["document_id"], f["page"]) for f in summary["failures"]}
        assert summary["pages"] == len(wanted), path.name
        assert summary["parsed"] + len(failed) == len(wanted), path.name
        assert failed <= wanted, path.name
