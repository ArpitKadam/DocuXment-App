"""Each parser's own output, cut down to the shapes seen in real runs."""

from typing import Any

from app.ingestion.adapters import from_docling, from_mineru, from_paddle


def docling_box(left: float, top: float, right: float, bottom: float) -> dict[str, Any]:
    """Docling measures item boxes from the bottom left."""
    return {"l": left, "t": top, "r": right, "b": bottom, "coord_origin": "BOTTOMLEFT"}


def docling_text(label: str, text: str, top: float, layer: str = "body") -> dict[str, Any]:
    return {
        "label": label,
        "text": text,
        "content_layer": layer,
        "children": [],
        "prov": [{"page_no": 3, "bbox": docling_box(100, top, 300, top - 20)}],
    }


def cell(row: int, column: int, text: str) -> dict[str, Any]:
    return {"start_row_offset_idx": row, "start_col_offset_idx": column, "text": text}


DOCLING = {
    "pages": {"3": {"size": {"width": 400.0, "height": 800.0}}},
    "body": {"children": [{"$ref": "#/groups/0"}, {"$ref": "#/tables/0"}]},
    "furniture": {"children": []},
    "groups": [{"label": "list", "children": [{"$ref": "#/texts/1"}, {"$ref": "#/texts/0"}]}],
    "texts": [
        docling_text("list_item", "second", 600),
        docling_text("section_header", "1.0 Scope", 700),
        docling_text("page_footer", "Page 3", 40, layer="furniture"),
    ],
    "tables": [
        {
            "label": "table",
            "children": [],
            "prov": [{"page_no": 3, "bbox": docling_box(40, 400, 360, 200)}],
            "data": {
                "num_rows": 2,
                "num_cols": 2,
                "table_cells": [cell(0, 0, "Valve"), cell(0, 1, "Green"), cell(1, 0, "Pump")],
            },
        }
    ],
    "pictures": [],
}


def test_docling_follows_the_tree_and_flips_the_boxes() -> None:
    blocks = from_docling(DOCLING)

    assert [(b.type, b.text.split("\n")[0]) for b in blocks] == [
        ("heading", "1.0 Scope"),
        ("text", "second"),
        ("table", "Valve | Green"),
        ("text", "Page 3"),
    ]
    assert blocks[0].bbox == (0.25, 0.125, 0.75, 0.15)
    assert blocks[2].rows == [["Valve", "Green"], ["Pump", ""]]


def spans(*parts: str) -> list[dict[str, str]]:
    return [{"type": "text", "content": part} for part in parts]


def table_html(cells: str) -> str:
    return f"<table><tbody>{cells}</tbody></table>"


HTML = table_html(
    "<tr><td colspan=2>Unit &amp; area</td></tr><tr><td rowspan=2>1</td><td>A</td></tr>"
    "<tr><td>B</td></tr>"
)
ROWS = [["Unit & area", ""], ["1", "A"], ["", "B"]]


def test_mineru_reads_spans_tables_and_captions() -> None:
    blocks = from_mineru(
        {
            "pages": [
                {
                    "blocks": [
                        {
                            "type": "paragraph_title",
                            "bbox": [0.1, 0.1, 0.5, 0.12],
                            "content": spans("1.0 ", "Scope"),
                        },
                        {
                            "type": "table",
                            "bbox": [0.1, 0.2, 0.9, 0.5],
                            "content": [
                                {
                                    "type": "table_caption",
                                    "bbox": [0.1, 0.2, 0.9, 0.22],
                                    "content": spans("Table 1"),
                                },
                                {
                                    "type": "table_body",
                                    "bbox": [0.1, 0.23, 0.9, 0.5],
                                    "content": HTML,
                                },
                            ],
                        },
                        {
                            "type": "image",
                            "bbox": [0.1, 0.6, 0.9, 0.9],
                            "content": [
                                {"type": "image_body", "bbox": [0.1, 0.6, 0.9, 0.9], "content": ""}
                            ],
                        },
                    ]
                }
            ]
        }
    )

    assert [(b.type, b.text.split("\n")[0]) for b in blocks] == [
        ("heading", "1.0 Scope"),
        ("text", "Table 1"),
        ("table", "Unit & area | "),
        ("figure", ""),
    ]
    assert blocks[2].rows == ROWS
    assert blocks[2].bbox == (0.1, 0.23, 0.9, 0.5)


def paddle_block(label: str, content: str, top: int) -> dict[str, Any]:
    return {"block_label": label, "block_content": content, "block_bbox": [100, top, 300, top + 40]}


def test_paddle_scales_pixels_and_reads_html_tables() -> None:
    blocks = from_paddle(
        {
            "width": 400,
            "height": 800,
            "parsing_res_list": [
                paddle_block("doc_title", "NRC", 40),
                paddle_block("table", HTML, 100),
                paddle_block("image", "", 200),
                paddle_block("text", "  ", 300),
            ],
        }
    )

    assert [b.type for b in blocks] == ["heading", "table", "figure"]
    assert blocks[0].bbox == (0.25, 0.05, 0.75, 0.1)
    assert blocks[1].rows == ROWS


def test_a_hostile_table_cannot_exhaust_memory() -> None:
    huge = table_html("<tr><td colspan=999999999 rowspan=999999999>x</td></tr>")

    [block] = from_paddle(
        {"width": 400, "height": 800, "parsing_res_list": [paddle_block("table", huge, 0)]}
    )

    assert block.rows is not None
    assert len(block.rows) * len(block.rows[0]) <= 100 * 100
