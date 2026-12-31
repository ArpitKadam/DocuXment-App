from app.ingestion.adams import Document
from app.ingestion.corpus import pick_reports


def report(number: int, title: str, pages: int | None) -> Document:
    return Document(accession_number=f"ML24001A{number:03d}", title=title, estimated_pages=pages)


def test_picks_mid_sized_research_reports_spread_over_the_whole_range() -> None:
    wanted = [report(i, f"NUREG/CR-{i}", 80) for i in range(10)]
    unwanted = [
        report(20, "NUREG-1650, answers to questions", 80),
        report(21, "NUREG/CR-9 too long", 400),
        report(22, "NUREG/IA-1 too short", 5),
        report(23, "NUREG/CR-2 unknown length", None),
    ]

    picked = pick_reports([*wanted, *unwanted], count=5)

    assert [d.accession_number for d in picked] == [
        wanted[i].accession_number for i in (0, 2, 4, 6, 8)
    ]
    assert pick_reports(wanted[:3], count=5) == wanted[:3]
