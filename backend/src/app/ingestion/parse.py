"""Parse the downloaded PDFs: `uv run python -m app.ingestion.parse`.

Every page ends up `ok`, `blank` or `unreadable`; none is dropped. The files are
untrusted, so any failure is recorded against the page or document and the run goes on.
"""

import hashlib
import io
import logging
from collections import Counter
from itertools import islice
from pathlib import Path
from typing import Any

import pdfplumber
import pypdfium2 as pdfium
from pdfminer.pdfpage import PDFPage
from pydantic import ValidationError

from app.core.document import Page, ParsedDocument
from app.core.settings import DataSettings
from app.ingestion.pdfplumber_parser import parse_blocks, visible
from app.ingestion.render import render_page
from app.ingestion.score import judge, measure

logger = logging.getLogger(__name__)

# Change the revision when the output changes, so saved results are made again.
PARSER = f"pdfplumber {pdfplumber.__version__} r2"
MAX_PAGES = 2000


def parse_file(path: Path, data_dir: Path) -> ParsedDocument:
    content = path.read_bytes()
    document = ParsedDocument(
        document_id=path.stem, sha256=hashlib.sha256(content).hexdigest(), parser=PARSER
    )
    try:
        with pdfium.PdfDocument(content) as renderer:
            count = len(renderer)
            if not 0 < count <= MAX_PAGES:
                document.error = "too many pages" if count else "no pages"
                return document
            # Not used as a context manager: closing it builds every page in the file.
            # The pages are closed one by one below, and the buffer is ours.
            text = pdfplumber.open(io.BytesIO(content))
            # The two libraries read the file separately. If they disagree, pdfplumber
            # could be made to walk far more pages than the limit above allows.
            if sum(1 for _ in islice(PDFPage.create_pages(text.doc), MAX_PAGES + 1)) != count:
                document.error = "page counts disagree"
                return document
            images = data_dir / "pages" / path.stem
            images.mkdir(parents=True, exist_ok=True)
            for index in range(count):
                document.pages.append(_parse_page(renderer, text, index, images, data_dir))
    except Exception as error:  # both libraries raise many types on a bad file
        logger.warning("%s cannot be read: %s", path.stem, type(error).__name__)
        document.pages = []
        document.error = f"cannot read: {type(error).__name__}"
    return document


def _parse_page(
    renderer: pdfium.PdfDocument,
    text: Any,
    index: int,
    images: Path,
    data_dir: Path,
) -> Page:
    page = Page(number=index + 1, status="unreadable")
    try:
        rendered = renderer[index]
        page.width, page.height = (round(side, 2) for side in rendered.get_size())
        image = images / f"{page.number:04d}.png"
        render_page(rendered, image)
        page.image = image.relative_to(data_dir).as_posix()

        source = text.pages[index]
        content = visible(source)
        page.signals = measure(content)
        page.status, page.reason = judge(page.signals)
        if page.status == "ok":
            page.blocks = parse_blocks(content)
        source.close()
    except Exception as error:  # one bad page must not lose the rest
        logger.warning("%s page %d: %s", images.name, page.number, type(error).__name__)
        page.status, page.reason = "unreadable", f"parser error: {type(error).__name__}"
        page.blocks = []
    return page


def _is_current(saved: Path, path: Path) -> bool:
    """Whether a saved result still describes this file and this parser."""
    try:
        document = ParsedDocument.model_validate_json(saved.read_bytes())
    except ValidationError:
        logger.warning("%s: saved result is damaged, parsing again", path.stem)
        return False
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return document.sha256 == digest and document.parser == PARSER


def _save(document: ParsedDocument, target: Path) -> None:
    part = target.with_name(target.name + ".part")
    part.write_text(document.model_dump_json(), encoding="utf-8")
    part.replace(target)


def parse_folder(data_dir: Path) -> list[ParsedDocument]:
    """Parse what is new or changed, and return it."""
    output = data_dir / "parsed" / "pdfplumber"
    output.mkdir(parents=True, exist_ok=True)
    parsed = []
    for path in sorted((data_dir / "pdfs").glob("*.pdf")):
        target = output / f"{path.stem}.json"
        if target.is_file() and _is_current(target, path):
            continue
        document = parse_file(path, data_dir)
        try:
            _save(document, target)
        except ValueError as error:  # something in the file cannot be written out
            logger.warning("%s cannot be saved: %s", path.stem, type(error).__name__)
            document.pages = []
            document.error = f"cannot save: {type(error).__name__}"
            _save(document, target)
        parsed.append(document)
    return parsed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # pdfminer warns about harmless font quirks on most NRC files.
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    documents = parse_folder(DataSettings().data_dir)
    pages = Counter((p.status, p.reason) for document in documents for p in document.pages)
    logger.info("%d documents parsed", len(documents))
    for (status, reason), number in sorted(pages.items()):
        logger.info("%5d pages %s %s", number, status, reason)
    for document in documents:
        if document.error:
            logger.info("%s: %s", document.document_id, document.error)


if __name__ == "__main__":
    main()
