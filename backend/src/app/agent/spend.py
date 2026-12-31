"""What Gemini has cost so far, kept in PostgreSQL, and the cap on it.

A call's worst possible cost is reserved before it is sent and replaced by the real
cost afterwards. A call whose outcome is unknown stays charged at the worst case.
"""

from decimal import Decimal
from typing import Any

import psycopg
from psycopg import sql


class SpendCapReached(Exception):
    """Sending this call could take the total past the cap."""


class SpendLedger:
    def __init__(
        self, connection: dict[str, Any], cap_usd: Decimal, table: str = "gemini_calls"
    ) -> None:
        self._connection = connection
        self.cap_usd = cap_usd
        self._table = sql.Identifier(table)
        self._run(
            "CREATE TABLE IF NOT EXISTS {} ("
            "id bigserial PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(), "
            "purpose text NOT NULL, cost_usd numeric(12, 8) NOT NULL, "
            "input_tokens integer, output_tokens integer, "
            "thought_tokens integer, cached_tokens integer)"
        )

    def _run(self, query: str, parameters: tuple[Any, ...] = ()) -> Any:
        with psycopg.connect(**self._connection) as connection:
            cursor = connection.execute(sql.SQL(query).format(self._table), parameters)
            return cursor.fetchone() if cursor.description else None

    def spent(self) -> Decimal:
        return Decimal(self._run("SELECT coalesce(sum(cost_usd), 0) FROM {}")[0])

    def reserve(self, purpose: str, worst_case_usd: Decimal) -> int:
        with psycopg.connect(**self._connection) as connection:
            # One reservation at a time, so parallel calls see each other.
            connection.execute("SELECT pg_advisory_xact_lock(hashtext('gemini_spend'))")
            total = sql.SQL("SELECT coalesce(sum(cost_usd), 0) FROM {}").format(self._table)
            spent = connection.execute(total).fetchone()[0]  # type: ignore[index]
            if spent + worst_case_usd > self.cap_usd:
                raise SpendCapReached(f"${spent:.4f} of ${self.cap_usd} spent")
            insert = sql.SQL("INSERT INTO {} (purpose, cost_usd) VALUES (%s, %s) RETURNING id")
            row = connection.execute(insert.format(self._table), (purpose, worst_case_usd))
            return int(row.fetchone()[0])  # type: ignore[index]

    def settle(self, call_id: int, cost_usd: Decimal, tokens: tuple[int, int, int, int]) -> None:
        self._run(
            "UPDATE {} SET cost_usd = %s, input_tokens = %s, output_tokens = %s, "
            "thought_tokens = %s, cached_tokens = %s WHERE id = %s",
            (cost_usd, *tokens, call_id),
        )
