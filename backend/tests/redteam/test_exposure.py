"""Nothing is reachable from the network, and secrets cannot enter an image."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]


@pytest.mark.parametrize("name", ["compose.yaml", "compose.test.yaml"])
def test_published_ports_bind_to_this_machine_only(name: str) -> None:
    text = (ROOT / "infra" / name).read_text(encoding="utf-8")
    published = re.findall(r'"([\d.:]*\d+:\d+)"', text)

    assert published
    assert all(port.startswith("127.0.0.1:") for port in published), published


def test_image_build_context_is_an_allow_list() -> None:
    lines = [
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]

    assert lines[0] == "**"
    allowed = {line[1:] for line in lines if line.startswith("!")}
    assert allowed == {"pyproject.toml", "uv.lock", "README.md", "LICENSE", "backend/src/**"}
