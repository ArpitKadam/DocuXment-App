"""MinerU 4: ONNX layout and OCR models plus a small vision model. Output is its Middle JSON."""

import json
import os
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from protocol import MODELS, serve

os.environ.setdefault("MINERU_HOME", str(MODELS / "mineru"))
os.environ.setdefault("HF_HOME", str(MODELS / "huggingface"))
# "auto" picks the CPU on cards under 6 GB.
os.environ.setdefault("MINERU_MODEL_ONNX_DEVICE", "gpu")
os.environ.setdefault("MINERU_MAX_CONCURRENT_WINDOWS", "1")
TIER = os.environ.get("MINERU_TIER", "standard")


def setup() -> Any:
    from mineru import parse as mineru_parse

    def parse(pdf: str, page: int) -> Any:
        result = mineru_parse(
            pdf, tier=TIER, ocr_mode="auto", page_range=str(page), image_analysis=False
        )
        return json.loads(result.to_json())

    device = os.environ["MINERU_MODEL_ONNX_DEVICE"]
    return parse, device, {"mineru": version("mineru"), "tier": TIER}


if __name__ == "__main__":
    serve(setup)
