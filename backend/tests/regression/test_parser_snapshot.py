"""Parser output changes only on purpose.

After an intended change, delete the snapshot, run this test once and review the diff.
"""

import json
from pathlib import Path
from typing import Any

from pdf_factory import REPORT, PageSpec, make_pdf, picture

from app.ingestion.parse import parse_file

SNAPSHOT = Path(__file__).parent / "snapshots" / "pdfplumber_report.json"


def rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 3)
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    return [rounded(item) for item in value] if isinstance(value, list) else value


def test_generated_report_parses_as_before(tmp_path: Path) -> None:
    path = tmp_path / "ML24001A001.pdf"
    path.write_bytes(make_pdf(REPORT, PageSpec(picture(0, 0, 612, 792))))

    result = parse_file(path, tmp_path).model_dump(mode="json")
    result = rounded({key: result[key] for key in ("document_id", "pages", "error")})

    if not SNAPSHOT.exists():
        SNAPSHOT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        raise AssertionError("snapshot written; review it and run again")
    assert result == json.loads(SNAPSHOT.read_text(encoding="utf-8"))
