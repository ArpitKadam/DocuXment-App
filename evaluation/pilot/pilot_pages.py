"""Page types and storage measured on the parsed pilot documents.

uv run python evaluation/pilot/pilot_pages.py
"""

import json
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def megabytes(folder: Path) -> float:
    return round(sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) / 1e6, 1)


def main() -> None:
    data = ROOT / "data"
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest.values() if isinstance(manifest, dict) else manifest
    years = {
        e["accession_number"]: (e.get("document_date") or "")[:4]
        for e in entries
        if isinstance(e, dict)
    }
    documents = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((data / "parsed" / "pdfplumber").glob("*.json"))
    ]
    pages = [(d["document_id"], page) for d in documents for page in d["pages"]]
    text = [sum(len(b["text"]) for b in p["blocks"]) for _, p in pages if p["status"] == "ok"]

    def has(kind: str) -> int:
        return sum(any(b["type"] == kind for b in p["blocks"]) for _, p in pages)

    record = {
        "documents": len(documents),
        "pages": len(pages),
        "status": dict(Counter(p["status"] for _, p in pages)),
        "unreadable_reasons": dict(Counter(p["reason"] for _, p in pages if p["status"] != "ok")),
        "unreadable_by_year": dict(
            Counter(years.get(i, "?") for i, p in pages if p["status"] != "ok")
        ),
        "pages_by_year": dict(Counter(years.get(i, "?") for i, _ in pages)),
        "pages_with_table": has("table"),
        "pages_with_figure": has("figure"),
        "mean_characters_per_readable_page": round(statistics.mean(text)),
        "megabytes": {name: megabytes(data / name) for name in ("pdfs", "pages", "parsed")},
    }
    target = Path(__file__).resolve().parent / "results" / "pilot_pages.json"
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
