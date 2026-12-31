"""Fetch the models into data/models. The fermi models need HF_TOKEN.

uv run --project backend/localmodels --env-file .env python backend/localmodels/download.py
"""

import os
import sys
import time
from pathlib import Path

from catalog import MODELS

os.environ.setdefault(
    "HF_HOME", str(Path(__file__).resolve().parents[2] / "data/models/huggingface")
)
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # plain HTTP resumes after a stall
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

from huggingface_hub import snapshot_download  # noqa: E402  (reads the settings above)

failed = []
for name, (repo, _) in MODELS.items():
    for attempt in range(1, 6):
        try:
            snapshot_download(repo, ignore_patterns=["onnx/*", "openvino/*", "*.onnx", "*.gguf"])
            print(f"{name}: downloaded", flush=True)
            break
        except OSError as error:  # covers network and HTTP errors
            print(f"{name}: attempt {attempt} failed: {type(error).__name__}", flush=True)
            time.sleep(5 * attempt)
    else:
        failed.append(name)
sys.exit(f"not downloaded: {', '.join(failed)}" if failed else 0)
