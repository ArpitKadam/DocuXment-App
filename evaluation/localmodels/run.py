"""Time every local model on the same text and save speed and memory.

uv run python evaluation/localmodels/run.py [model ...]
"""

import json
import os
import statistics
import sys
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "backend" / "localmodels"))

from catalog import MODELS  # noqa: E402
from parsing.measure import measure  # noqa: E402

from localmodels.batches import build  # noqa: E402

TIMEOUT_SECONDS = 45 * 60


def page_texts() -> list[str]:
    texts = []
    for path in sorted((ROOT / "data" / "parsed" / "pdfplumber").glob("*.json")):
        for page in json.loads(path.read_text(encoding="utf-8"))["pages"]:
            if text := "\n".join(b["text"] for b in page["blocks"] if b["text"]):
                texts.append(text)
    return texts


def main(names: list[str]) -> None:
    work = ROOT / "data" / "evaluation" / "localmodels"
    work.mkdir(parents=True, exist_ok=True)
    groups = {}
    for group, batches in build(page_texts()).items():
        groups[group] = work / f"{group}.json"
        groups[group].write_text(json.dumps(batches), encoding="utf-8")
    python = (
        ROOT
        / "backend/localmodels/.venv"
        / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    )
    command = [str(python), str(ROOT / "backend/localmodels/worker.py")]

    (HERE / "results").mkdir(exist_ok=True)
    for name in names or list(MODELS):
        kind = MODELS[name][1]
        wanted = ["rerank"] if kind == "rerank" else ["query", "documents"]
        jobs = [
            {"document_id": group, "page": number, "pdf": str(groups[group])}
            for group in wanted
            for number in range(1, len(json.loads(groups[group].read_text("utf-8"))) + 1)
        ]
        out = work / name
        with mock.patch.dict(os.environ, {"LOCAL_MODEL": name}):
            summary = measure(command, jobs, out, timeout=TIMEOUT_SECONDS)

        lines = [json.loads(line) for line in (out / "results.jsonl").open(encoding="utf-8")]
        timings = {}
        for group in wanted:
            done = [x for x in lines if x.get("document_id") == group and "seconds" in x]
            done = [x for x in done if "error" not in x]
            if not done:
                continue
            seconds = sorted(x["seconds"] for x in done)
            items = sum(x["native"]["items"] for x in done)
            timings[group] = {
                "batches": len(done),
                "median_seconds": round(statistics.median(seconds), 3),
                "worst_seconds": round(seconds[-1], 3),
                "items_per_second": round(items / max(sum(seconds), 0.001), 1),
                **{k: v for k, v in done[0]["native"].items() if k != "items"},
            }
        keep = ["failures", "load_seconds", "peak_ram_gb", "peak_gpu_gb", "device", "versions"]
        record = {"model": name, "repository": MODELS[name][0], "kind": kind, "timings": timings}
        record |= {key: summary[key] for key in keep}
        target = HERE / "results" / f"{name}.json"
        target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(name, json.dumps(timings), f"failures: {len(summary['failures'])}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
