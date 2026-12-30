"""The one output format every parser produces: document, page, blocks."""

from typing import Literal

from pydantic import BaseModel

# Left, top, right, bottom, as fractions of the page as displayed.
Bbox = tuple[float, float, float, float]


class Block(BaseModel):
    type: Literal["text", "heading", "table", "figure"]
    bbox: Bbox
    text: str = ""
    rows: list[list[str]] | None = None


class Signals(BaseModel):
    """Cheap facts about a page, used to decide whether a parser can read it."""

    characters: int = 0
    image_coverage: float = 0
    garbled: float = 0
    drawings: int = 0


class Page(BaseModel):
    number: int
    width: float = 0
    height: float = 0
    image: str = ""
    status: Literal["ok", "blank", "unreadable"]
    reason: str = ""
    signals: Signals = Signals()
    # In reading order.
    blocks: list[Block] = []


class ParsedDocument(BaseModel):
    document_id: str
    sha256: str
    parser: str
    pages: list[Page] = []
    error: str = ""
