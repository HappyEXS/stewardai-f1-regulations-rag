"""Model embeddingow - ladowany RAZ, przy starcie procesu.

Rodzina E5 wymaga prefiksow "query: " / "passage: ". Trzymamy je w configu,
zeby podmiana na model bez prefiksow (np. BGE-M3) byla zmiana wartosci w .env,
a nie zmiana kodu.
"""

from __future__ import annotations

import logging

import anyio

from app.config import Settings

logger = logging.getLogger(__name__)


class Encoder:
    """Cienkie opakowanie na SentenceTransformer, z normalizacja wektorow.

    Normalizujemy przy kodowaniu, bo indeks HNSW uzywa `vector_cosine_ops`.
    """

    def __init__(self, settings: Settings) -> None:
        # Import lokalny: sentence-transformers ciagnie torch, a modul
        # config/testy nie powinny placic za to sekundami importu.
        from sentence_transformers import SentenceTransformer

        logger.info("Laduje model embeddingow: %s (CPU)", settings.embedding_model)
        self._model = SentenceTransformer(settings.embedding_model, device="cpu")
        self._batch_size = settings.embedding_batch_size
        self._query_prefix, self._passage_prefix = settings.embedding_prefixes

        # sentence-transformers 6.x przemianowal ta metode; obslugujemy obie nazwy,
        # zeby podbicie wersji biblioteki nie wywalalo startu aplikacji.
        get_dim = getattr(
            self._model,
            "get_embedding_dimension",
            None,
        ) or self._model.get_sentence_embedding_dimension
        actual = int(get_dim())
        if actual != int(settings.embedding_dim):
            raise RuntimeError(
                f"Model {settings.embedding_model} zwraca wektor o wymiarze {actual}, "
                f"a EMBEDDING_DIM={settings.embedding_dim}. Popraw .env."
            )
        self.dim = actual
        logger.info("Model zaladowany, wymiar wektora: %d", self.dim)

    # --- API synchroniczne (uzywane przez ingest) ---

    def encode_passages(self, texts: list[str]) -> list[list[float]]:
        prefixed = [f"{self._passage_prefix}{t}" for t in texts]
        vectors = self._model.encode(
            prefixed,
            batch_size=self._batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [v.tolist() for v in vectors]

    def encode_query(self, text: str) -> list[float]:
        vector = self._model.encode(
            f"{self._query_prefix}{text}",
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vector.tolist()

    # --- API asynchroniczne (uzywane przez FastAPI) ---

    async def aencode_query(self, text: str) -> list[float]:
        """Kodowanie jest CPU-bound, wiec schodzi z petli zdarzen do watku."""
        return await anyio.to_thread.run_sync(self.encode_query, text)
