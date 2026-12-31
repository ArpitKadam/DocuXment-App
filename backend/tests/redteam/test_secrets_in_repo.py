"""No `.env` file or key is in the code. CI also runs gitleaks over the whole history.

Reads only files Git would commit, so the real `.env` is never opened.
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]
ENV_EXAMPLE = (ROOT / ".env.example").read_text(encoding="utf-8")
ENV_NAMES = re.findall(r"^([A-Z0-9_]+)=", ENV_EXAMPLE, flags=re.MULTILINE)
PLACEHOLDERS = ("test-only", "ci-only")

KEY_FORMATS = [
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),  # Google
    re.compile(r"hf_[A-Za-z0-9]{30,}"),  # Hugging Face
    re.compile(r"gh[pousr]_[A-Za-z0-9]{36}"),  # GitHub
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]
ASSIGNMENTS = [
    # NAME=value or NAME: value, for every name listed in .env.example
    re.compile(rf"\b(?:{'|'.join(ENV_NAMES)})[ \t]*[=:][ \t]*([A-Za-z0-9_+/.=-]{{8,}})"),
    # api_key = "value" and similar, written into code
    re.compile(
        r"(?i)(?:password|secret|token|api_key|primary_key|secondary_key)\w*"
        r"[\"']?[ \t]*[=:][ \t]*[\"']([^\"'\s$]{8,})[\"']"
    ),
]


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def committable_files() -> list[str]:
    listing = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    assert listing.returncode == 0, listing.stderr
    return [name for name in listing.stdout.split("\0") if name and (ROOT / name).is_file()]


def has_key(text: str) -> bool:
    if any(pattern.search(text) for pattern in KEY_FORMATS):
        return True
    return any(
        not value.startswith(PLACEHOLDERS)
        for pattern in ASSIGNMENTS
        for value in pattern.findall(text)
    )


def test_no_env_file_would_be_committed() -> None:
    env_files = [name for name in committable_files() if ".env" in Path(name).name]

    assert env_files == [".env.example"]


def test_env_file_is_ignored_by_git() -> None:
    assert git("check-ignore", "--quiet", ".env").returncode == 0


def test_env_example_has_no_values() -> None:
    assert ENV_NAMES
    assert re.findall(r"^([A-Z0-9_]+)=[ \t]*\S", ENV_EXAMPLE, flags=re.MULTILINE) == []


def test_no_key_is_in_any_file() -> None:
    leaking = [
        name
        for name in committable_files()
        if has_key((ROOT / name).read_text(encoding="utf-8", errors="ignore"))
    ]

    assert leaking == [], "files that contain something shaped like a key"


# The samples are assembled at run time so this file does not trip its own check.
@pytest.mark.parametrize(
    "sample",
    [
        "AIza" + "a" * 35,
        "hf_" + "b" * 34,
        "GEMINI_API_KEY" + "=" + "c" * 20,
        "ADAMS_PRIMARY_KEY" + ": " + "0f" * 16,
        "api_key" + ' = "' + "d" * 16 + '"',
    ],
)
def test_detector_catches_planted_keys(sample: str) -> None:
    assert has_key(sample)
