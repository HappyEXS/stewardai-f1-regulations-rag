# =============================================================================
# Jeden obraz - lokalnie i na wdrozeniu. Roznica sprowadza sie wylacznie do
# zmiennych srodowiskowych podanych przy uruchomieniu.
# =============================================================================

# --- etap 1: build frontendu -------------------------------------------------
FROM node:22-alpine AS frontend

WORKDIR /build
# Najpierw manifesty - warstwa z zaleznosciami przezywa zmiany w kodzie.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build


# --- etap 2: runtime ---------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    # Cache modelu embeddingow - montowany jako nazwany wolumen,
    # zeby model nie byl pobierany przy kazdym starcie kontenera.
    HF_HOME=/home/app/.cache/huggingface

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /home/app/.cache/huggingface \
    && chown -R app:app /home/app

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY ingest ./ingest
# Zbudowany frontend trafia tam, gdzie main.py szuka plikow statycznych.
COPY --from=frontend /build/dist ./static

USER app
EXPOSE 8000

# PORT z env - platformy wdrozeniowe (Render, Railway) wstrzykuja go same.
# `sh -c` jest konieczne, bo forma exec nie rozwija ${PORT}.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
