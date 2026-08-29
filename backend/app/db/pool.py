"""Asynchroniczna pula polaczen do Postgresa.

Wektory przekazujemy jako literal tekstowy z rzutowaniem `%s::vector`, dzieki
czemu nie potrzebujemy dodatkowego adaptera typow - jedna zaleznosc mniej.
"""

from __future__ import annotations

from collections.abc import Sequence

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import Settings


def vector_literal(values: Sequence[float]) -> str:
    """Zamienia wektor na literal pgvector: [0.1,0.2,...]."""
    return "[" + ",".join(f"{float(v):.7g}" for v in values) + "]"


def make_pool(settings: Settings) -> AsyncConnectionPool:
    """Tworzy pule (jeszcze nie otwarta - `await pool.open()` robi lifespan)."""
    return AsyncConnectionPool(
        conninfo=settings.database_url,
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        open=False,
        kwargs={"row_factory": dict_row},
    )
