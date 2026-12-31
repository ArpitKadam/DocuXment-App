"""The fast, rule-based parser: text layer only, no OCR.

ponytail: lines are read straight across the page, so two-column pages interleave.
The heavier parsers handle layout.
"""

from statistics import median
from typing import Any

from app.core.document import Bbox, Block, utf8_safe

# A picture this large is the page scan itself, not a figure on the page.
FIGURE_AREA = (0.03, 0.85)


def _inside(item: dict[str, Any], box: tuple[float, ...]) -> bool:
    x = (item["x0"] + item["x1"]) / 2
    y = (item["top"] + item["bottom"]) / 2
    return bool(box[0] <= x <= box[2] and box[1] <= y <= box[3])


def visible(page: Any) -> Any:
    """The page without repeated characters or anything outside the crop box."""
    return page.dedupe_chars().filter(lambda item: _inside(item, page.cropbox))


def parse_blocks(page: Any) -> list[Block]:
    """Blocks of a page returned by `visible`."""
    left, top, right, bottom = page.cropbox

    def place(box: tuple[float, ...]) -> Bbox:
        def fraction(value: float, start: float, end: float) -> float:
            return round(min(1.0, max(0.0, (value - start) / (end - start))), 4)

        return (
            fraction(box[0], left, right),
            fraction(box[1], top, bottom),
            fraction(box[2], left, right),
            fraction(box[3], top, bottom),
        )

    blocks = []
    table_boxes = []
    for table in page.find_tables():
        rows = [[utf8_safe((cell or "").strip()) for cell in row] for row in table.extract()]
        # A single framed cell is a boxed paragraph, not a table.
        if len(rows) < 2 or len(rows[0]) < 2 or not any(any(row) for row in rows):
            continue
        table_boxes.append(table.bbox)
        text = "\n".join(" | ".join(row) for row in rows)
        blocks.append(Block(type="table", bbox=place(table.bbox), text=text, rows=rows))

    outside_tables = page.filter(
        lambda item: (
            item.get("object_type") != "char" or not any(_inside(item, box) for box in table_boxes)
        )
    )
    blocks += _text_blocks(outside_tables.extract_text_lines(), place)

    area = (right - left) * (bottom - top)
    for image in page.images:
        box = (image["x0"], image["top"], image["x1"], image["bottom"])
        share = (box[2] - box[0]) * (box[3] - box[1]) / area
        if FIGURE_AREA[0] <= share < FIGURE_AREA[1]:
            blocks.append(Block(type="figure", bbox=place(box)))

    return sorted(blocks, key=lambda block: (round(block.bbox[1], 2), block.bbox[0]))


def _text_blocks(lines: list[dict[str, Any]], place: Any) -> list[Block]:
    """Join lines into headings and paragraphs by spacing, size and weight."""
    if not lines:
        return []
    body = median(char["size"] for line in lines for char in line["chars"])

    def style(line: dict[str, Any]) -> tuple[float, bool]:
        size = median(char["size"] for char in line["chars"])
        bold = all("Bold" in char["fontname"] for char in line["chars"])
        return size, len(line["text"]) <= 120 and (size >= body * 1.15 or bold)

    groups: list[tuple[bool, list[dict[str, Any]]]] = []
    previous: tuple[float, bool] | None = None
    for line in lines:
        size, heading = style(line)
        if previous is not None:
            last = groups[-1][1][-1]
            gap = line["top"] - last["bottom"]
            joins = (
                heading == previous[1]
                and abs(size - previous[0]) <= 1
                and gap <= 0.8 * (last["bottom"] - last["top"])
            )
        if previous is not None and joins:
            groups[-1][1].append(line)
        else:
            groups.append((heading, [line]))
        previous = size, heading

    return [
        Block(
            type="heading" if heading else "text",
            text=utf8_safe("\n".join(line["text"] for line in group)),
            bbox=place(
                (
                    min(line["x0"] for line in group),
                    min(line["top"] for line in group),
                    max(line["x1"] for line in group),
                    max(line["bottom"] for line in group),
                )
            ),
        )
        for heading, group in groups
    ]
