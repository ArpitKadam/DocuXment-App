"""Run a parser as a separate program and record speed, memory and failures.

A worker is called as `<command> job.json results.jsonl`. It appends one JSON line
when its models are loaded and one per page, so a crash keeps what was finished.
"""

import contextlib
import json
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import psutil

SAMPLE_SECONDS = 0.5
GIGABYTE = 1024**3


def _gpu_bytes() -> int:
    """Memory in use on the first GPU, by every program."""
    if not shutil.which("nvidia-smi"):
        return 0
    query = ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
    result = subprocess.run(query, capture_output=True, text=True, check=False)  # noqa: S603
    used = result.stdout.split()
    return int(used[0]) * 1024**2 if result.returncode == 0 and used else 0


def _tree(process: psutil.Process) -> list[psutil.Process]:
    try:
        return [process, *process.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def _memory(process: psutil.Process) -> tuple[int, int]:
    """Resident and private bytes of a process and everything it started."""
    resident = private = 0
    for member in _tree(process):
        try:
            info = member.memory_info()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        resident += info.rss
        # Private bytes (Windows) are not reduced when memory is paged out.
        private += getattr(info, "private", info.rss)
    return resident, private


def _stop(process: psutil.Process) -> None:
    for member in reversed(_tree(process)):
        with contextlib.suppress(psutil.NoSuchProcess):
            member.kill()


def _read_lines(results: Path) -> list[dict[str, Any]]:
    lines = []
    if results.is_file():
        for text in results.read_text(encoding="utf-8").splitlines():
            try:
                lines.append(json.loads(text))
            except json.JSONDecodeError:  # a line cut short by a crash
                continue
    return lines


def _finished(lines: list[dict[str, Any]]) -> dict[tuple[str, int], dict[str, Any]]:
    return {(line["document_id"], line["page"]): line for line in lines if line["type"] == "page"}


def measure(
    command: list[str],
    pages: list[dict[str, Any]],
    out: Path,
    timeout: float,
    resume: bool = False,
) -> dict[str, Any]:
    """With `resume`, pages that already succeeded are kept and not parsed again."""
    if out.exists() and not resume:
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    job, results = out / "job.json", out / "results.jsonl"
    done = {key for key, line in _finished(_read_lines(results)).items() if "error" not in line}
    todo = [page for page in pages if (page["document_id"], page["page"]) not in done]
    job.write_text(json.dumps({"pages": todo}), encoding="utf-8")
    if results.is_file():  # start on a new line even after a line cut short
        with results.open("a", encoding="utf-8") as file:
            file.write("\n")

    gpu_before = _gpu_bytes()
    peak_resident = peak_private = peak_gpu = 0
    timed_out = False
    started = time.monotonic()
    # A file, not a pipe: a chatty library must not block on a full buffer.
    with (out / "log.txt").open("wb") as log, tempfile.TemporaryDirectory() as scratch:
        child = subprocess.Popen(  # noqa: S603
            [*command, str(job.resolve()), str(results.resolve())],
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=scratch,
        )
        process = psutil.Process(child.pid)
        while child.poll() is None:
            resident, private = _memory(process)
            peak_resident = max(peak_resident, resident)
            peak_private = max(peak_private, private)
            peak_gpu = max(peak_gpu, _gpu_bytes() - gpu_before)
            if time.monotonic() - started > timeout:
                timed_out = True
                _stop(process)
                child.wait()
                break
            time.sleep(SAMPLE_SECONDS)
    elapsed = time.monotonic() - started

    lines = _read_lines(results)
    ready: dict[str, Any] = next((line for line in lines if line["type"] == "ready"), {})
    finished = _finished(lines)

    seconds, failures = [], []
    for page in pages:
        key = (page["document_id"], page["page"])
        line = finished.get(key)
        if line is None:
            error = "timed out" if timed_out else "process ended"
        elif "error" in line:
            error = line["error"]
        else:
            seconds.append(line["seconds"])
            name = f"{key[0]}_{key[1]:04d}.json"
            (out / name).write_text(json.dumps(line["native"]), encoding="utf-8")
            continue
        failures.append({"document_id": key[0], "page": key[1], "error": error})

    return {
        "pages": len(pages),
        "parsed": len(seconds),
        "failures": failures,
        "load_seconds": ready.get("load_seconds"),
        "seconds_per_page": {
            "mean": round(statistics.mean(seconds), 2),
            "median": round(statistics.median(seconds), 2),
            "max": round(max(seconds), 2),
        }
        if seconds
        else None,
        "total_seconds": round(elapsed, 1),
        "peak_ram_gb": round(peak_resident / GIGABYTE, 2),
        "peak_private_gb": round(peak_private / GIGABYTE, 2),
        "peak_gpu_gb": round(peak_gpu / GIGABYTE, 2),
        "device": ready.get("device"),
        "versions": ready.get("versions"),
        "exit_code": child.returncode,
    }
