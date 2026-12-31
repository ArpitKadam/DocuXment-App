"""Docling: layout, tables and OCR. Output is `DoclingDocument.export_to_dict()`."""

import os
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from protocol import MODELS, serve

os.environ.setdefault("HF_HOME", str(MODELS / "huggingface"))


def setup() -> Any:
    import torch
    from docling.datamodel.accelerator_options import AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions,
        RapidOcrOptions,
        TableFormerMode,
        TableStructureOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    device = "cuda" if torch.cuda.is_available() else "cpu"
    options = PdfPipelineOptions(
        do_ocr=True,
        do_table_structure=True,
        table_structure_options=TableStructureOptions(
            mode=TableFormerMode.ACCURATE, do_cell_matching=True
        ),
        ocr_options=RapidOcrOptions(backend="torch", lang=["en"]),
        accelerator_options=AcceleratorOptions(device=device),
        ocr_batch_size=1,
        layout_batch_size=1,
        table_batch_size=1,
    )
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    converter.initialize_pipeline(InputFormat.PDF)

    def parse(pdf: str, page: int) -> Any:
        return converter.convert(pdf, page_range=(page, page)).document.export_to_dict()

    return parse, device, {"docling": version("docling"), "torch": torch.__version__}


if __name__ == "__main__":
    serve(setup)
