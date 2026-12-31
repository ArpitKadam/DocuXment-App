"""A local page for checking a sample of the parser checks against the page images.

    uv run python evaluation/parsing/make_review.py

Open data/evaluation/comparison/review.html, tick the wrong checks, then copy the
result at the bottom. The checks quote untrusted documents, so all of it is escaped.
"""

import json
import random
from html import escape
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PAGES = 50
SEED = 50
MEANING = {
    "text": "This phrase is on the page",
    "order": "The first phrase comes before the second",
    "row": "These values are in the same table row",
    "column": "These values are in the same table column",
}
# No document text goes into the script: it only reads the boxes and their fixed ids.
SCRIPT = """
const boxes = [...document.querySelectorAll('input')];
const result = document.getElementById('result');
function update() {
  const wrong = boxes.filter(b => b.checked).map(b => b.id);
  localStorage.setItem('wrong-checks', JSON.stringify(wrong));
  result.value = wrong.length ? 'Wrong: ' + wrong.join(', ') : 'All correct';
}
const saved = JSON.parse(localStorage.getItem('wrong-checks') || '[]');
boxes.forEach(b => { b.checked = saved.includes(b.id); b.onchange = update; });
update();
"""


def page_html(entries: list[tuple[str, dict[str, Any]]]) -> str:
    sections = []
    for number, (page_id, entry) in enumerate(entries, start=1):
        items = []
        for index, check in enumerate(entry["checks"], start=1):
            values = check.get("cells") or [
                check[key] for key in ("text", "first", "second") if key in check
            ]
            quoted = " and ".join(f"<q>{escape(str(value))}</q>" for value in values)
            box = f'<input type="checkbox" id="{escape(page_id)}:{index}">'
            meaning = MEANING.get(check.get("type", ""), "Check")
            items.append(f"<li><label>{box} {meaning}: {quoted}</label></li>")
        sections.append(
            f"<section><h2>{number} of {len(entries)}: {escape(page_id)} "
            f"({escape(str(entry['kind']))})</h2>"
            f'<img loading="lazy" src="pages/{escape(page_id)}.png" alt="page image">'
            f"<ul>{''.join(items)}</ul></section>"
        )
    return (
        '<!doctype html><meta charset="utf-8"><title>Check the parser checks</title>'
        "<style>body{font:16px/1.5 sans-serif;margin:1rem}section{display:grid;"
        "grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:0 1rem;margin-bottom:2rem}"
        "h2{grid-column:1/-1}img{width:100%;border:1px solid #888}ul{position:sticky;top:0;"
        "align-self:start;list-style:none;padding:0}li{margin-bottom:.75rem}q{background:#fe9}"
        "textarea{width:100%;height:6rem}</style>"
        "<h1>Tick only the checks that are wrong</h1>"
        "<p>Compare each check with the page image. When done, copy the box at the bottom "
        "into the chat. Ticks are kept if you close the page.</p>"
        f"{''.join(sections)}<textarea id='result' readonly></textarea>"
        f"<script>{SCRIPT}</script>"
    )


def main() -> None:
    data = ROOT / "data" / "evaluation" / "comparison"
    checks = json.loads((data / "checks.json").read_text(encoding="utf-8"))
    chosen = sorted(random.Random(SEED).sample(sorted(checks), PAGES))  # noqa: S311
    target = data / "review.html"
    target.write_text(page_html([(i, checks[i]) for i in chosen]), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
