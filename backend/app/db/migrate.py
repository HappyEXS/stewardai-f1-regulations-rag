"""Idempotentna inicjalizacja schematu.

Uruchamiana automatycznie przy starcie aplikacji (lifespan) oraz recznie:

    docker compose run --rm app python -m app.db.migrate

Schemat jest tworzony z Pythona, a nie skryptem w /docker-entrypoint-initdb.d,
bo EMBEDDING_DIM musi trafic do DDL (`vector(N)`) - a jedynym zrodlem prawdy
dla tej wartosci jest konfiguracja aplikacji. Skrypt initdb odpala sie tylko
raz w zyciu wolumenu i nie widzi env aplikacji.
"""

from __future__ import annotations

import asyncio
import logging
import re

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.config import REGULATION_TYPES, Settings, get_settings

logger = logging.getLogger(__name__)

TABLE = "chunks"


def _ddl_statements(settings: Settings) -> list[sql.Composed | sql.SQL]:
    dim = int(settings.embedding_dim)
    if not 1 <= dim <= 16000:
        raise ValueError(f"EMBEDDING_DIM poza zakresem pgvector: {dim}")

    return [
        sql.SQL("CREATE EXTENSION IF NOT EXISTS vector"),
        # Uwaga na kolumne generowana content_tsv: literal 'english' jest
        # koercowany do regconfig juz na etapie parsowania, wiec wyrazenie
        # jest IMMUTABLE i Postgres akceptuje je w GENERATED ALWAYS AS.
        sql.SQL(
            """
            CREATE TABLE IF NOT EXISTS {table} (
                id              BIGSERIAL PRIMARY KEY,
                content         TEXT        NOT NULL,
                embedding       vector({dim}) NOT NULL,
                regulation_type TEXT        NOT NULL DEFAULT 'sporting'
                    CONSTRAINT chunks_regulation_type_allowed
                    CHECK (regulation_type IN ({types})),
                year            INT         NOT NULL,
                article         TEXT,
                source_url      TEXT,
                page            INT,
                content_hash    TEXT        NOT NULL,
                created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
                content_tsv     tsvector
                                GENERATED ALWAYS AS (to_tsvector({fts}, content)) STORED
            )
            """
        ).format(
            table=sql.Identifier(TABLE),
            dim=sql.SQL(str(dim)),
            types=sql.SQL(", ").join(sql.Literal(t) for t in REGULATION_TYPES),
            fts=sql.Literal(settings.fts_language),
        ),
        # Idempotencja ingestu: ten sam fragment nie wejdzie drugi raz.
        sql.SQL(
            "CREATE UNIQUE INDEX IF NOT EXISTS chunks_content_hash_key ON {table} (content_hash)"
        ).format(table=sql.Identifier(TABLE)),
        # Wyszukiwanie wektorowe (cosine - encoder normalizuje wektory).
        sql.SQL(
            "CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw "
            "ON {table} USING hnsw (embedding vector_cosine_ops)"
        ).format(table=sql.Identifier(TABLE)),
        # Full-text search.
        sql.SQL(
            "CREATE INDEX IF NOT EXISTS chunks_content_tsv_gin "
            "ON {table} USING gin (content_tsv)"
        ).format(table=sql.Identifier(TABLE)),
        # Filtrowanie po metadanych - gotowe na wiele typow regulacji i wiele lat.
        sql.SQL(
            "CREATE INDEX IF NOT EXISTS chunks_regtype_year "
            "ON {table} (regulation_type, year)"
        ).format(table=sql.Identifier(TABLE)),
        # CHECK uzgadniany z REGULATION_TYPES przy kazdym starcie.
        # CREATE TABLE IF NOT EXISTS nie ruszy ograniczenia na istniejacej
        # tabeli, wiec bez tego dopisanie typu regulacji w kodzie wymagaloby
        # recznego ALTER TABLE na kazdym srodowisku osobno.
        sql.SQL(
            "ALTER TABLE {table} DROP CONSTRAINT IF EXISTS chunks_regulation_type_allowed"
        ).format(table=sql.Identifier(TABLE)),
        sql.SQL(
            "ALTER TABLE {table} ADD CONSTRAINT chunks_regulation_type_allowed "
            "CHECK (regulation_type IN ({types}))"
        ).format(
            table=sql.Identifier(TABLE),
            types=sql.SQL(", ").join(sql.Literal(t) for t in REGULATION_TYPES),
        ),
    ]


_EXISTING_DIM_SQL = """
    SELECT format_type(a.atttypid, a.atttypmod) AS coltype
    FROM pg_attribute a
    WHERE a.attrelid = to_regclass(%s) AND a.attname = 'embedding' AND a.attnum > 0
"""


async def _assert_dim_matches(conn: psycopg.AsyncConnection, settings: Settings) -> None:
    """Wykrywa rozjazd miedzy EMBEDDING_DIM a istniejaca tabela.

    Bez tego zmiana modelu embeddingow konczy sie nieczytelnym bledem przy
    pierwszym INSERT zamiast jasnego komunikatu przy starcie.
    """
    async with conn.cursor() as cur:
        await cur.execute(_EXISTING_DIM_SQL, (TABLE,))
        row = await cur.fetchone()
    if not row:
        return
    match = re.search(r"vector\((\d+)\)", row["coltype"])
    if not match:
        return
    existing = int(match.group(1))
    if existing != int(settings.embedding_dim):
        raise RuntimeError(
            f"Tabela '{TABLE}' ma embedding vector({existing}), a EMBEDDING_DIM={settings.embedding_dim}. "
            f"Ustaw zgodna wartosc albo przeladuj korpus na czystej bazie "
            f"(docker compose down -v && docker compose up)."
        )


async def run_migrations(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    async with await psycopg.AsyncConnection.connect(
        settings.database_url, row_factory=dict_row
    ) as conn:
        await _assert_dim_matches(conn, settings)
        async with conn.cursor() as cur:
            for statement in _ddl_statements(settings):
                await cur.execute(statement)
        await conn.commit()
    logger.info(
        "Schemat gotowy: tabela %s, vector(%s), fts=%s",
        TABLE,
        settings.embedding_dim,
        settings.fts_language,
    )


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    asyncio.run(run_migrations(settings))
    print(f"OK: schemat '{TABLE}' zainicjalizowany (idempotentnie).")


if __name__ == "__main__":
    main()
