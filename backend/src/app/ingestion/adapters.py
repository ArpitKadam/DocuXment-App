"""Turn each heavy parser's own output into our blocks.

The workers run the libraries in their own environments and hand back their JSON;
everything that interprets it is here, where CI can test it without them.
"""

from collections.abc import Sequence
from html.parser import HTMLParser
from typing import Any, Literal

from app.core.document import Bbox, Block, utf8_safe

DOCLING_HEADINGS = {"title", "section_header"}
MINERU_HEADINGS = {"doc_title", "paragraph_title"}
MINERU_PICTURES = {"image", "chart"}
PADDLE_HEADINGS = {"doc_title", "paragraph_title"}
PADDLE_PICTURES = {"image", "chart", "header_image", "footer_image"}
# A real table is far smaller; model output must not decide how much memory we use.
MAX_SPAN = 100
MAX_COLUMNS = 100
MAX_ROWS = 2000


def _box(corners: Sequence[float], width: float = 1.0, height: float = 1.0) -> Bbox:
    """Left, top, right, bottom in the parser's own units, as fractions of the page."""

    def fraction(value: float, size: float) -> float:
        return round(min(1.0, max(0.0, value / size)), 4)

    left, top, right, bottom = corners
    return (
        fraction(left, width),
        fraction(top, height),
        fraction(right, width),
        fraction(bottom, height),
    )


def _table(bbox: Bbox, rows: list[list[str]]) -> Block:
    rows = [[utf8_safe(value.strip()) for value in row] for row in rows]
    return Block(type="table", bbox=bbox, rows=rows, text="\n".join(" | ".join(r) for r in rows))


class _TableReader(HTMLParser):
    """Cells of an HTML table, with merged cells filling their grid positions with ""."""

    def __init__(self) -> None:
        super().__init__()
        self.cells: dict[tuple[int, int], str] = {}
        self.row, self.column = -1, 0
        self.open: tuple[int, int] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.row, self.column = self.row + 1, 0
        elif tag in ("td", "th") and 0 <= self.row < MAX_ROWS:
            while (self.row, self.column) in self.cells:
                self.column += 1
            values = dict(attrs)
            down, across = (_span(values.get(name)) for name in ("rowspan", "colspan"))
            for row in range(self.row, min(self.row + down, MAX_ROWS)):
                for column in range(self.column, min(self.column + across, MAX_COLUMNS)):
                    self.cells.setdefault((row, column), "")
            self.open = (self.row, self.column) if self.column < MAX_COLUMNS else None

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th", "tr"):
            self.open = None

    def handle_data(self, data: str) -> None:
        if self.open:
            self.cells[self.open] += data


def _span(value: str | None) -> int:
    return min(int(value), MAX_SPAN) if value and value.isdigit() else 1


def _html_rows(html: str) -> list[list[str]]:
    reader = _TableReader()
    reader.feed(html)
    reader.close()
    if not reader.cells:
        return []
    height = max(row for row, _ in reader.cells) + 1
    width = max(column for _, column in reader.cells) + 1
    return [[reader.cells.get((r, c), "") for c in range(width)] for r in range(height)]


def _spans(content: Any) -> str:
    """The text of a MinerU block: a string, or a list of spans or nested items."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(_spans(item.get("content")) for item in content)
    return ""


def from_mineru(native: dict[str, Any]) -> list[Block]:
    """Middle JSON for a single page. Boxes are already fractions from the top left."""
    blocks: list[Block] = []

    def text(kind: Literal["text", "heading"], bbox: Bbox, content: Any) -> None:
        if value := _spans(content).strip():
            blocks.append(Block(type=kind, bbox=bbox, text=utf8_safe(value)))

    for page in native["pages"]:
        for block in page["blocks"]:
            label, content = block["type"], block.get("content")
            bbox = _box(block["bbox"])
            if label == "table" or label in MINERU_PICTURES:
                if label in MINERU_PICTURES:
                    blocks.append(Block(type="figure", bbox=bbox))
                for child in content or []:
                    place = _box(child.get("bbox", block["bbox"]))
                    if child["type"] == "table_body":
                        blocks.append(_table(place, _html_rows(_spans(child.get("content")))))
                    elif not child["type"].endswith("_body"):  # captions and footnotes
                        text("text", place, child.get("content"))
            elif label in ("list", "index") and isinstance(content, list):
                for item in content:
                    text(
                        "text",
                        _box(item.get("bbox", block["bbox"])),
                        item.get("content"),
                    )
            else:
                text("heading" if label in MINERU_HEADINGS else "text", bbox, content)
    return blocks


def from_paddle(native: dict[str, Any]) -> list[Block]:
    """PaddleOCR-VL's JSON for a single page. Boxes are pixels from the top left."""
    width, height = native["width"], native["height"]
    blocks: list[Block] = []
    for block in native["parsing_res_list"]:
        label, content = block["block_label"], block.get("block_content") or ""
        bbox = _box(block["block_bbox"], width, height)
        if label in PADDLE_PICTURES:
            blocks.append(Block(type="figure", bbox=bbox))
        elif label == "table":
            blocks.append(_table(bbox, _html_rows(content)))
        elif content.strip():
            kind: Literal["text", "heading"] = "heading" if label in PADDLE_HEADINGS else "text"
            blocks.append(Block(type=kind, bbox=bbox, text=utf8_safe(content.strip())))
    return blocks


def from_docling(native: dict[str, Any]) -> list[Block]:
    """`DoclingDocument.export_to_dict()` for a single page."""
    size = next(iter(native["pages"].values()))["size"]
    width, height = size["width"], size["height"]

    def place(item: dict[str, Any]) -> Bbox:
        box = item["prov"][0]["bbox"]
        top, bottom = box["t"], box["b"]
        if box["coord_origin"] == "BOTTOMLEFT":
            top, bottom = height - top, height - bottom
        return _box((box["l"], top, box["r"], bottom), width, height)

    def resolve(reference: str) -> tuple[str, dict[str, Any]]:
        _, kind, index = reference.split("/")
        return kind, native[kind][int(index)]

    blocks: list[Block] = []
    seen: set[str] = set()

    def add(reference: str) -> None:
        if reference in seen:
            return
        seen.add(reference)
        kind, item = resolve(reference)
        if item.get("prov"):
            if kind == "tables":
                data = item["data"]
                rows = [[""] * data["num_cols"] for _ in range(data["num_rows"])]
                for cell in data["table_cells"]:
                    rows[cell["start_row_offset_idx"]][cell["start_col_offset_idx"]] = cell["text"]
                blocks.append(_table(place(item), rows))
            elif kind == "pictures":
                blocks.append(Block(type="figure", bbox=place(item)))
            elif kind == "texts" and item["text"].strip():
                block_type = "heading" if item["label"] in DOCLING_HEADINGS else "text"
                blocks.append(
                    Block(type=block_type, bbox=place(item), text=utf8_safe(item["text"]))
                )
        for child in item.get("children", []):
            add(child["$ref"])

    for root in ("body", "furniture"):
        for child in native.get(root, {}).get("children", []):
            add(child["$ref"])
    # Page headers and footers may hang from no tree at all.
    for index, item in enumerate(native.get("texts", [])):
        if item.get("content_layer") == "furniture":
            add(f"#/texts/{index}")
    return blocks
