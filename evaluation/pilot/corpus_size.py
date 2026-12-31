"""How big the corpus would be: every matching ADAMS document for the candidate sites.

    uv run python evaluation/pilot/corpus_size.py

Searches only; nothing is downloaded. Needs ADAMS_PRIMARY_KEY.
"""

import json
from datetime import date
from pathlib import Path

import httpx

from app.core.settings import AdamsSettings
from app.ingestion.adams import AdamsSearch
from app.ingestion.corpus import END, GUIDANCE_TYPES, MAX_PAGES, SITE_TYPES, SITES, START


def main() -> None:
    settings = AdamsSettings()
    seen: dict[str, tuple[str, str, int | None]] = {}
    cut_short: list[str] = []
    headers = {"User-Agent": "docuxment-research-downloader"}
    with httpx.Client(timeout=60, headers=headers) as client:
        search = AdamsSearch(client, settings.adams_primary_key, delay=0.5)
        queries: list[tuple[str, str, str | None]] = [
            (t, site, d) for t in SITE_TYPES for site, ds in SITES.items() for d in ds
        ]
        queries += [(t, "guidance", None) for t in GUIDANCE_TYPES]
        for document_type, site, docket in queries:
            found = search.find(document_type, START, END, 10_000, docket, max_pages=MAX_PAGES)
            if len(found) >= MAX_PAGES * 100:
                cut_short.append(f"{document_type} {docket}")
            for document in found:
                # One report often covers several units; count it once.
                value = (document_type, site, document.estimated_pages)
                seen.setdefault(document.accession_number, value)
            print(document_type, site, docket or "", len(found), flush=True)

    groups: dict[str, dict[str, dict[str, int]]] = {"by_type": {}, "by_site": {}}
    for document_type, site, pages in seen.values():
        for group, key in (("by_type", document_type), ("by_site", site)):
            row = groups[group].setdefault(key, {"documents": 0, "pages": 0, "no_page_count": 0})
            row["documents"] += 1
            row["pages"] += pages or 0
            row["no_page_count"] += pages is None
    record = {
        "searched": date.today().isoformat(),
        "from": START.isoformat(),
        "to": END.isoformat(),
        "documents": len(seen),
        "pages": sum(pages or 0 for _, _, pages in seen.values()),
        "cut_short": cut_short,
        **groups,
    }
    target = Path(__file__).resolve().parent / "results" / "corpus_size.json"
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
