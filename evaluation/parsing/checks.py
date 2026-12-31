"""The factual checks a parser's output either passes or fails.

text: the phrase is there. order: the first phrase comes before the second.
row: these values share a table row. column: these values share a table column.
"""

import re
import unicodedata
from typing import Any

from app.core.document import Block

# A shorter value must be a whole cell, or "1" would be found inside "12".
WHOLE_CELL_BELOW = 4
SAME = str.maketrans(
    dict.fromkeys("‐‑‒–—−", "-") | dict.fromkeys("‘’", "'") | dict.fromkeys("“”", '"')
)


def normalise(text: str) -> str:
    """Ignore case, spacing, look-alike characters and words split across lines."""
    text = unicodedata.normalize("NFKC", text).translate(SAME).casefold()
    return re.sub(r"\s+", "", re.sub(r"(?<=[a-z])-\s*(?=[a-z])", "", text))


def valid(check: dict[str, Any]) -> bool:
    kind = check.get("type")
    if kind == "text":
        values = [check.get("text")]
    elif kind == "order":
        values = [check.get("first"), check.get("second")]
    elif kind in ("row", "column"):
        values = check.get("cells") or []
        if len(values) < 2:
            return False
    else:
        return False
    return all(isinstance(value, str) and normalise(value) for value in values)


def _in_cell(value: str, cell: str) -> bool:
    return value == cell if len(value) < WHOLE_CELL_BELOW else value in cell


def _distinct(values: list[str], cells: list[str]) -> bool:
    """Each value is found in a cell of its own."""
    if not values:
        return True
    return any(
        _in_cell(values[0], cell) and _distinct(values[1:], cells[:i] + cells[i + 1 :])
        for i, cell in enumerate(cells)
    )


def passes(check: dict[str, Any], blocks: list[Block]) -> bool:
    kind = check["type"]
    if kind in ("text", "order"):
        page = normalise("\n".join(block.text for block in blocks))
        if kind == "text":
            return normalise(check["text"]) in page
        first = page.find(normalise(check["first"]))
        second = normalise(check["second"])
        return first >= 0 and page.find(second, first + 1) >= 0
    values = [normalise(value) for value in check["cells"]]
    for block in blocks:
        rows = [[normalise(cell) for cell in row] for row in block.rows or []]
        if kind == "column":
            width = max((len(row) for row in rows), default=0)
            rows = [[row[i] for row in rows if i < len(row)] for i in range(width)]
        if any(_distinct(values, row) for row in rows):
            return True
    return False
