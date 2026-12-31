import pytest
from parsing.checks import passes, valid

from app.core.document import Block

BOX = (0.0, 0.0, 1.0, 1.0)
BLOCKS = [
    Block(type="heading", bbox=BOX, text="Summary of  Findings"),
    Block(type="text", bbox=BOX, text="The pump was inopera-\nble for 12 days."),
    Block(
        type="table",
        bbox=BOX,
        rows=[["Unit", "Findings"], ["1", "12"], ["2", "3"]],
        text="Unit | Findings\n1 | 12\n2 | 3",
    ),
]


@pytest.mark.parametrize(
    ("check", "expected"),
    [
        ({"type": "text", "text": "summary of findings"}, True),
        ({"type": "text", "text": "pump was inoperable for 12 days"}, True),
        ({"type": "text", "text": "pump was operable"}, False),
        ({"type": "order", "first": "Summary of Findings", "second": "The pump"}, True),
        ({"type": "order", "first": "The pump", "second": "Summary of Findings"}, False),
        ({"type": "row", "cells": ["1", "12"]}, True),
        # "3" belongs to unit 2, and a short value must be the whole cell.
        ({"type": "row", "cells": ["1", "3"]}, False),
        ({"type": "row", "cells": ["2", "1"]}, False),
        ({"type": "column", "cells": ["Findings", "3"]}, True),
        ({"type": "column", "cells": ["Unit", "12"]}, False),
    ],
)
def test_checks(check: dict[str, object], expected: bool) -> None:
    assert passes(check, BLOCKS) is expected


def test_nothing_parsed_fails_every_check() -> None:
    assert not passes({"type": "text", "text": "pump"}, [])


def test_checks_that_could_not_be_scored_are_rejected() -> None:
    assert valid({"type": "row", "cells": ["a", "b"]})
    assert not valid({"type": "row", "cells": ["a"]})
    assert not valid({"type": "order", "first": "a", "second": ""})
    assert not valid({"type": "guess", "text": "a"})
