"""Punkt wejscia aplikacji.

Jeden serwis serwuje API pod /api i zbudowany frontend jako pliki statyczne
spod tego samego origin - dzieki temu nie ma zadnej konfiguracji CORS.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import get_settings
from app.db.migrate import run_migrations
from app.db.pool import make_pool
from app.embeddings.encoder import Encoder
from app.llm.factory import build_llm_client

logger = logging.getLogger(__name__)

# Frontend wrzuca tu vite build (dist/) na etapie budowania obrazu.
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    # httpx loguje na INFO kazde zapytanie HTTP - w tym kazdy pojedynczy plik
    # pobierany z HuggingFace przy pierwszym starcie. Nasze logi gina w tym szumie.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    logger.info("Start StewardAI (port=%s)", settings.port)

    # 1. Schemat bazy - idempotentnie, przy kazdym starcie.
    await run_migrations(settings)

    # 2. Pula polaczen.
    pool = make_pool(settings)
    await pool.open(wait=True, timeout=30)

    # 3. Model embeddingow - RAZ, nie per request.
    encoder = Encoder(settings)

    # 4. Klient LLM.
    llm = build_llm_client(settings)

    app.state.settings = settings
    app.state.pool = pool
    app.state.encoder = encoder
    app.state.llm = llm
    logger.info("StewardAI gotowy (LLM=%s)", llm.model)

    try:
        yield
    finally:
        await llm.aclose()
        await pool.close()
        logger.info("StewardAI zatrzymany")


app = FastAPI(
    title="StewardAI",
    description="Q&A nad regulacjami FIA - retrieval hybrydowy z cytowaniem zrodel.",
    version="0.1.0",
    lifespan=lifespan,
)

class CachedStaticFiles(StaticFiles):
    """StaticFiles z poprawnym cache'owaniem dla aplikacji z hashowanymi assetami.

    Bez tego FastAPI nie wysyla zadnego `Cache-Control`, wiec przegladarka
    stosuje cache heurystyczny i potrafi podac stary `index.html` - a ten
    wskazuje na stare pliki assets/index-<hash>.js. Efekt: po wdrozeniu
    uzytkownik siedzi na poprzedniej wersji, mimo ze serwer ma juz nowa.

    Podzial jest standardowy dla buildow Vite:
      - index.html      -> no-cache: zawsze rewalidacja (ETag zalatwia to 304-ka),
      - assets/<hash>.* -> immutable na rok: nazwa pliku zmienia sie z trescia,
                           wiec stary plik nigdy nie stanie sie nieaktualny.
    """

    IMMUTABLE = "public, max-age=31536000, immutable"
    REVALIDATE = "no-cache"

    def file_response(self, full_path, stat_result, scope, status_code=200):  # type: ignore[override]
        response = super().file_response(full_path, stat_result, scope, status_code)
        path = scope.get("path", "")
        response.headers["Cache-Control"] = (
            self.IMMUTABLE if path.startswith("/assets/") else self.REVALIDATE
        )
        return response


app.include_router(router)

# Mount na koncu: /api jest juz zarejestrowane, wiec statyki nie przechwyca API.
if STATIC_DIR.is_dir():
    app.mount("/", CachedStaticFiles(directory=STATIC_DIR, html=True), name="static")
else:  # dev bez zbudowanego frontendu - API dziala normalnie
    logger.warning("Brak katalogu %s - frontend nie bedzie serwowany", STATIC_DIR)
