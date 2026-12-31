"""The measuring harness, run against a small pretend parser."""

import json
import sys
from pathlib import Path
from typing import Any

from parsing.measure import measure

# Reads the job, reports ready, then behaves as each page's "kind" says.
FAKE_WORKER = """
import json, sys, time
job = json.load(open(sys.argv[1]))
with open(sys.argv[2], "a") as out:
    def say(**line):
        print(json.dumps(line), file=out, flush=True)
    print("library chatter on stdout")
    say(type="ready", load_seconds=1.5, device="cpu", versions={"fake": "1"})
    time.sleep(1.5)  # long enough for memory to be sampled
    for page in job["pages"]:
        base = {"type": "page", "document_id": page["document_id"], "page": page["page"]}
        if page["kind"] == "bad":
            say(**base, seconds=0.1, error="ValueError: cannot read")
        elif page["kind"] == "crash":
            sys.exit(3)
        elif page["kind"] == "hang":
            time.sleep(60)
        else:
            say(**base, seconds=2.0, native={"text": "hello"})
"""


def run(folder: Path, *kinds: str, timeout: float = 30) -> dict[str, Any]:
    worker = folder / "worker.py"
    worker.write_text(FAKE_WORKER, encoding="utf-8")
    pages = [
        {"document_id": "ML24001A001", "page": number, "kind": kind, "pdf": "x.pdf"}
        for number, kind in enumerate(kinds, start=1)
    ]
    return measure([sys.executable, str(worker)], pages, folder / "out", timeout=timeout)


def test_records_time_memory_and_native_output(tmp_path: Path) -> None:
    summary = run(tmp_path, "ok", "ok")

    assert (summary["pages"], summary["parsed"], summary["failures"]) == (2, 2, [])
    assert summary["load_seconds"] == 1.5
    assert summary["seconds_per_page"] == {"mean": 2.0, "median": 2.0, "max": 2.0}
    assert summary["peak_ram_gb"] > 0
    assert summary["exit_code"] == 0
    saved = json.loads((tmp_path / "out" / "ML24001A001_0001.json").read_text(encoding="utf-8"))
    assert saved == {"text": "hello"}


def test_a_failed_page_is_recorded_and_the_rest_continue(tmp_path: Path) -> None:
    summary = run(tmp_path, "bad", "ok")

    assert summary["parsed"] == 1
    assert summary["failures"] == [
        {"document_id": "ML24001A001", "page": 1, "error": "ValueError: cannot read"}
    ]


def test_pages_lost_to_a_crash_are_counted_as_failures(tmp_path: Path) -> None:
    summary = run(tmp_path, "ok", "crash", "ok")

    assert (summary["parsed"], summary["exit_code"]) == (1, 3)
    assert [f["error"] for f in summary["failures"]] == ["process ended"] * 2


def test_a_hung_parser_is_stopped(tmp_path: Path) -> None:
    summary = run(tmp_path, "ok", "hang", timeout=3)

    assert summary["parsed"] == 1
    assert [f["error"] for f in summary["failures"]] == ["timed out"]


def test_output_from_an_earlier_run_is_not_reused(tmp_path: Path) -> None:
    run(tmp_path, "ok", "ok")

    assert run(tmp_path, "crash")["parsed"] == 0
    assert not (tmp_path / "out" / "ML24001A001_0002.json").exists()


PROTOCOL_WORKER = """
import sys
sys.path.insert(0, sys.argv.pop(1))
from protocol import serve

def setup():
    def parse(pdf, page):
        if page == 2:
            raise ValueError("cannot read")
        return {"page": page}
    return parse, "cpu", {"fake": "1"}

serve(setup)
"""


def test_the_workers_shared_loop_reports_each_page(tmp_path: Path) -> None:
    worker = tmp_path / "worker.py"
    worker.write_text(PROTOCOL_WORKER, encoding="utf-8")
    pages = [{"document_id": "ML24001A001", "page": n, "pdf": "x.pdf"} for n in (1, 2, 3)]
    parsers = Path(__file__).resolve().parents[2] / "parsers"

    summary = measure(
        [sys.executable, str(worker), str(parsers)], pages, tmp_path / "out", timeout=30
    )

    assert (summary["parsed"], summary["device"]) == (2, "cpu")
    assert summary["failures"] == [
        {"document_id": "ML24001A001", "page": 2, "error": "ValueError: cannot read"}
    ]


def test_a_resumed_run_parses_only_what_is_missing(tmp_path: Path) -> None:
    worker = tmp_path / "worker.py"
    worker.write_text(
        "import json, sys\n"
        "job = json.load(open(sys.argv[1]))\n"
        "with open(sys.argv[2], 'a') as out:\n"
        "    for p in job['pages']:\n"
        "        line = {'type': 'page', 'seconds': 1, 'native': len(job['pages'])}\n"
        "        out.write(json.dumps(line | p) + '\\n')\n",
        encoding="utf-8",
    )
    command = [sys.executable, str(worker)]
    pages = [{"document_id": "a", "page": number} for number in (1, 2, 3)]
    measure(command, pages[:1], tmp_path / "out", timeout=60)

    summary = measure(command, pages, tmp_path / "out", timeout=60, resume=True)

    assert summary["parsed"] == 3
    # The second run was given two pages; the first page's result was kept.
    assert (tmp_path / "out" / "a_0001.json").read_text() == "1"
    assert (tmp_path / "out" / "a_0002.json").read_text() == "2"
