"""PaddleOCR-VL: a layout model and a vision-language model. Output is its per-page JSON."""

import os
import sys
import sysconfig
import tempfile
from importlib.metadata import version
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from protocol import MODELS, serve

os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(MODELS / "paddle"))
os.environ.setdefault("HF_HOME", str(MODELS / "huggingface"))
VL_MODEL = "PaddleOCR-VL-1.8-0.9B"


def add_nvidia_libraries() -> None:
    """Let Windows find the DLLs that the nvidia-* wheels install."""
    for folder in Path(sysconfig.get_path("purelib")).glob("nvidia/*/bin"):
        os.add_dll_directory(str(folder))
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def setup() -> Any:
    if sys.platform == "win32":
        add_nvidia_libraries()
    import paddle
    import pypdfium2 as pdfium
    from paddleocr import PaddleOCRVL

    gpu = paddle.is_compiled_with_cuda() and paddle.device.cuda.device_count() > 0
    options: dict[str, Any] = {
        "pipeline_version": "v1.8",
        "device": "gpu:0" if gpu else "cpu",
        "enable_mkldnn": False,
    }
    # A separate llama.cpp server for the vision model, for cards too small to hold it.
    if url := os.environ.get("VL_SERVER_URL"):
        options.update(
            vl_rec_backend="llama-cpp-server",
            vl_rec_server_url=url,
            vl_rec_api_model_name=VL_MODEL,
            vl_rec_max_concurrency=1,
        )
    pipeline = PaddleOCRVL(**options)

    def parse(pdf: str, page: int) -> Any:
        # The pipeline takes whole files, so hand it a one-page copy.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            source, single = pdfium.PdfDocument(pdf), pdfium.PdfDocument.new()
            single.import_pages(source, [page - 1])
            path = str(Path(folder) / "page.pdf")
            single.save(path)
            single.close()
            source.close()
            results = [result.json["res"] for result in pipeline.predict(path, use_queues=False)]
        return results[0]

    versions = {"paddleocr": version("paddleocr"), "paddle": paddle.__version__}
    return parse, "gpu" if gpu else "cpu", versions


if __name__ == "__main__":
    serve(setup)
