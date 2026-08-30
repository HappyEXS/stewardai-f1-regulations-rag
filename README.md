# StewardAI

Q&A nad regulacjami sportowymi Formuły 1 (FIA Sporting Regulations) — pytania
o zasady, kary, procedury i format weekendu. Odpowiedzi powstają **wyłącznie**
z zaindeksowanych fragmentów regulaminu i zawsze niosą cytat artykułu; gdy
kontekst nie wystarcza, system odmawia zamiast zgadywać.

To pierwszy moduł. Schemat danych i sygnatury retrievalu są od początku
przygotowane na regulacje **techniczne** i **finansowe** — ich dodanie nie
wymaga przebudowy.

---

## Architektura: dwie fazy

```
   FAZA OFFLINE (ingest — uruchamiany na żądanie, nie usługa)
   ─────────────────────────────────────────────────────────
   PDF ──► parse (pypdf, strona po stronie)
       ──► chunking z zachowaniem numeru artykułu
       ──► embeddingi (sentence-transformers, CPU)
       ──► INSERT do Postgresa  ── content + embedding + metadane + tsvector
                                   (idempotentnie: sha256 treści + metadanych)

   FAZA ONLINE (serwowanie na żądanie — FastAPI)
   ─────────────────────────────────────────────
   pytanie ──► embedding pytania
           ──► retrieval hybrydowy:  pgvector (HNSW)  ┐
                                     full-text (GIN)  ┘──► scalanie RRF
           ──► [hook rerankingu — NoopReranker]
           ──► prompt z ponumerowanym kontekstem
           ──► LLMClient (dostawca wymienny przez env)
           ──► odpowiedź + panel źródeł (artykuł, rok, link)
```

Model embeddingów ładuje się **raz**, w `lifespan` aplikacji — nie per request.

### Struktura repo

```
StewardAI/
├─ docker-compose.yml          # db (pgvector) + app
├─ Dockerfile                  # multi-stage: node buduje frontend → python serwuje
├─ .env.example                # WSZYSTKIE zmienne środowiskowe
├─ backend/
│  ├─ requirements.txt         # wersje przypięte (==)
│  └─ app/
│     ├─ main.py               # FastAPI + lifespan + StaticFiles
│     ├─ config.py             # jedyne miejsce czytające env
│     ├─ api/                  # routes.py, schemas.py
│     ├─ db/                   # pool.py, migrate.py (schemat + indeksy)
│     ├─ embeddings/encoder.py # model ładowany raz
│     ├─ llm/                  # base.py (Protocol), openai_compatible.py, echo.py, factory.py
│     └─ rag/                  # retrieval.py, fusion.py, rerank.py, prompt.py, pipeline.py
├─ ingest/                     # osobny moduł CLI: __main__.py, pdf.py, chunker.py, loader.py
│  └─ samples/                 # fragmenty demo do smoke-testu
├─ frontend/                   # Vite + React + TypeScript
├─ scripts/make_sample_pdf.py  # generuje zastępczy PDF do demo
└─ tests/                      # chunker + scalanie RRF (bez bazy)
```

---

## Uruchomienie lokalne

Wymagania: Docker + Docker Compose. Nic poza tym — Python i Node żyją w obrazie.

```bash
cp .env.example .env          # domyślne wartości wystarczą do startu
docker compose up --build
```

Pierwszy start pobiera model embeddingów (~280 MB) do nazwanego wolumenu
`hf_cache` — kolejne starty są natychmiastowe. Aplikacja czeka na zdrowy
kontener `db` (`depends_on: condition: service_healthy`), a schemat bazy tworzy
się sam (idempotentnie) przy każdym starcie.

### Pobieranie oficjalnych regulaminów FIA

> **FIA nie udostępnia publicznego API.** `api.fia.com` to alias tego samego
> serwisu Drupal i zwraca HTML, nie JSON. Źródłem prawdy jest strona z listą
> dokumentów, a regulaminy to PDF-y pod `/system/files/documents/`.

Moduł [`ingest/fia_source.py`](ingest/fia_source.py) wyciąga metadane z **nazw
plików**, nie z otaczającego HTML-a — to znacznie odporniejsze na przebudowy
szablonu strony. FIA używa dwóch schematów nazewnictwa i oba są obsługiwane:

```
sezon 2026+   fia_2026_f1_regulations_-_section_b_sporting_-_iss_08_-_2026-08-05.pdf
              jeden dokument w sekcjach A–F

do 2025       fia_2025_formula_1_sporting_regulations_-_issue_5_-_2025-04-30.pdf
              2025_fia_formula_1_pu_financial_regulations_-_issue_8_-_2025-07-31.pdf
              osobny plik na typ; rok przed albo po "fia_", wydanie jako "issue_N"
```

```bash
# co jest dostępne (nic nie pobiera)
docker compose run --rm app python -m ingest.fetch --list

# pobierz regulamin sportowy 2026 i od razu załaduj do bazy
docker compose run --rm app python -m ingest.fetch --year 2026 --type sporting --ingest

# wszystkie sekcje sezonu 2026, bez ingestu
docker compose run --rm app python -m ingest.fetch --year 2026 --all
```

Trzy rzeczy, które moduł robi świadomie:

- **Wybiera najnowsze wydanie** każdego dokumentu (FIA publikuje poprawki
  w trakcie sezonu — dla 2026 sporting było ich 8). Ingest starszego wydania obok
  nowszego zapełniłby bazę sprzecznymi zapisami, a retrieval nie ma jak
  rozstrzygnąć, który obowiązuje. `--all-issues` wyłącza to zachowanie.
- **Respektuje `Crawl-delay: 10`** z `robots.txt` fia.com między pobraniami
  (`FIA_CRAWL_DELAY_S`). Ścieżki `/regulation` i `/system/files` nie są objęte
  żadną regułą `Disallow`.
- **Pomija pliki bez roku w nazwie** (`fia_formula_1_financial_regulations_-_issue_23_-_2025-02-26.pdf`)
  zamiast zgadywać sezon z daty publikacji. Błędnie przypisany rok trafiłby wprost
  do cytatu w odpowiedzi.

Pobieranie jest idempotentne: istniejący plik nie jest ściągany ponownie, a zapis
idzie przez plik tymczasowy, więc przerwane pobieranie nie zostawia obciętego PDF-a.

### Ingest

Ingest **nie jest usługą** — to skrypt uruchamiany na żądanie w tym samym obrazie:

```bash
# a) fragmenty demo — pełny przepływ bez żadnego PDF-a
docker compose run --rm app python -m ingest --seed

# b) prawdziwy PDF: połóż go w ./data/ (montowane jako /data w kontenerze)
docker compose run --rm app python -m ingest \
    --pdf /data/fia_sporting_2026.pdf \
    --regulation-type sporting \
    --year 2026 \
    --source-url https://www.fia.com/regulation/category/110

# c) podgląd chunkowania bez zapisu i bez liczenia embeddingów
docker compose run --rm app python -m ingest --pdf /data/reg.pdf --dry-run

# d) nadpisanie wcześniejszego zestawu dla (regulation_type, year, source_url)
docker compose run --rm app python -m ingest --pdf /data/reg.pdf --replace
```

Ingest jest **idempotentny**: powtórne uruchomienie na tym samym pliku nie tworzy
duplikatów (klucz `content_hash = sha256(regulation_type|year|article|content)`,
`ON CONFLICT DO NOTHING`). W logu zobaczysz, ile rekordów zapisano, a ile
pominięto jako duplikaty.

> **Windows / Git Bash:** ścieżka `/data/plik.pdf` zostanie po cichu zamieniona na
> `C:/Program Files/Git/data/plik.pdf` (konwersja ścieżek MSYS) i ingest zgłosi
> „nie znaleziono pliku". Poprzedź komendę `MSYS_NO_PATHCONV=1` albo użyj
> PowerShella. `ingest.fetch --ingest` tego nie dotyczy — buduje ścieżkę wewnątrz
> kontenera.

Repo **nie zawiera** PDF-a regulaminu FIA (prawa autorskie). Żeby przetestować
ścieżkę „prawdziwy PDF" bez niego, wygeneruj zastępczy dokument:

```bash
pip install -r backend/requirements-dev.txt
python scripts/make_sample_pdf.py data/sample_sporting_2026.pdf
docker compose run --rm app python -m ingest --pdf /data/sample_sporting_2026.pdf
```

### Co zobaczysz pod http://localhost:8000

Interfejs czatu: pole pytania, przykładowe pytania do kliknięcia, a po wysłaniu —
odpowiedź z cytatami w nawiasach kwadratowych i pod nią panel **Źródła**: numer
artykułu, typ regulacji, rok, strona, fragment tekstu, link do `source_url` oraz
informacja, którą ścieżką retrievalu dany fragment został znaleziony.

Przy `LLM_PROVIDER=echo` (domyślnie) odpowiedź nie jest generowana przez model —
to deterministyczny podgląd trafionych fragmentów, który dowodzi, że cały
przepływ działa. Ustaw `LLM_PROVIDER=openai_compatible` i `LLM_API_KEY`, żeby
dostać syntezowaną odpowiedź.

> **Uwaga o odmowie w trybie `echo`.** Odmowa („Nie znajduje tego w
> regulacjach.") ma dwie ścieżki: (1) pusty retrieval — zwarcie w `pipeline.py`,
> bez wołania LLM-a; (2) LLM stwierdza, że kontekst nie wystarcza — to egzekwuje
> **prompt**. Tryb `echo` realizuje tylko (1): nie jest modelem, więc nie ocenia
> trafności i na pytanie spoza regulaminu wypisze najbliższe znalezione fragmenty
> zamiast odmówić. Ścieżkę (2) testujesz dopiero z prawdziwym dostawcą LLM.

Jeśli port `5432` jest na Twoim hoście zajęty (np. przez lokalnego Postgresa),
ustaw w `.env` inną wartość `DB_PORT` — dotyczy to wyłącznie mapowania na hosta,
wewnątrz sieci compose aplikacja i tak łączy się na `db:5432`.

### Endpointy

| Metoda | Ścieżka | Opis |
|---|---|---|
| `GET`  | `/api/health` | 200 bez dotykania bazy — healthcheck platformy |
| `GET`  | `/api/ready`  | głębszy check: baza, model, liczba chunków |
| `POST` | `/api/ask`    | pytanie → odpowiedź + źródła |
| `POST` | `/api/search` | sam retrieval, bez LLM — do debugowania trafności |

```bash
curl -s localhost:8000/api/health
curl -s localhost:8000/api/ready
curl -s -X POST localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d "{\"question\":\"Jak działa kara pięciu sekund?\",\"regulation_types\":[\"sporting\"]}"
```

### Testy

```bash
python -m venv .venv
.venv/Scripts/python -m pip install pytest      # Linux/macOS: .venv/bin/python
.venv/Scripts/python -m pytest                  # chunker + RRF, bez bazy i bez modelu
```

---

## Schemat danych

Kolumny metadanych istnieją **od początku**, choć dziś wypełniamy tylko jeden typ:

| kolumna | typ | rola |
|---|---|---|
| `id` | `BIGSERIAL` | klucz główny |
| `content` | `TEXT` | treść chunku |
| `embedding` | `vector(EMBEDDING_DIM)` | wektor; wymiar z configu, nie z kodu |
| `regulation_type` | `TEXT` + `CHECK` | `sporting` \| `technical` \| `financial` |
| `year` | `INT` | np. 2026 |
| `article` | `TEXT` | numer artykułu, np. `54.1` |
| `source_url` | `TEXT` | link do dokumentu źródłowego |
| `page` | `INT NULL` | strona w PDF-ie |
| `content_hash` | `TEXT UNIQUE` | idempotencja ingestu |
| `content_tsv` | `tsvector GENERATED` | full-text search |

Indeksy: **HNSW** na `embedding` (`vector_cosine_ops`), **GIN** na `content_tsv`,
zwykły B-tree na `(regulation_type, year)` pod filtrowanie.

`CHECK` zamiast `ENUM` jest świadomy: dołożenie czwartego typu regulacji to jedna
migracja, bez `ALTER TYPE` i bez blokad.

---

## Zmienne środowiskowe

Pełna lista z komentarzami: [`.env.example`](.env.example). Skrót:

| zmienna | domyślnie (dev) | rola |
|---|---|---|
| `PORT` | `8000` | port serwera; platformy wdrożeniowe wstrzykują go same |
| `LOG_LEVEL` | `INFO` | poziom logowania |
| `DATABASE_URL` | `postgresql://stewardai:stewardai@db:5432/stewardai` | połączenie do Postgresa |
| `DB_POOL_MIN` / `DB_POOL_MAX` | `1` / `5` | rozmiar puli połączeń |
| `POSTGRES_USER` / `_PASSWORD` / `_DB` / `DB_PORT` | `stewardai` … | **tylko** kontener `db` w compose |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-base` | model embeddingów |
| `EMBEDDING_DIM` | `768` | wymiar wektora — weryfikowany przy starcie |
| `EMBEDDING_QUERY_PREFIX` / `_PASSAGE_PREFIX` | `query:` / `passage:` | prefiksy E5; dla BGE-M3 puste |
| `EMBEDDING_BATCH_SIZE` | `16` | wielkość batcha przy ingeście |
| `LLM_PROVIDER` | `openai_compatible` | `echo` \| `openai_compatible` |
| `LLM_API_BASE` | `https://api.openai.com/v1` | endpoint dostawcy |
| `LLM_API_KEY` | *(puste)* | klucz — **nigdy nie trafia do repo** |
| `LLM_MODEL` | `gpt-5-nano` | nazwa modelu u dostawcy |
| `LLM_MAX_TOKENS` / `LLM_TIMEOUT_S` | `400` / `60` | limit odpowiedzi, timeout |
| `LLM_TOKEN_PARAM` | `max_completion_tokens` | `max_completion_tokens` \| `max_tokens` |
| `LLM_TEMPERATURE` | *(puste)* | puste = nie wysyłaj parametru |
| `LLM_EXTRA_PARAMS` | `{"reasoning_effort":"minimal","verbosity":"low"}` | dodatkowe pola payloadu (JSON) |
| `RETRIEVAL_TOP_K` | `3` | ile fragmentów trafia do promptu — wprost przekłada się na koszt |
| `RETRIEVAL_CANDIDATES` | `20` | ilu kandydatów bierze każda ścieżka przed RRF |
| `RRF_K` | `60` | stała tłumiąca w Reciprocal Rank Fusion |
| `FTS_LANGUAGE` | `english` | słownik full-text search Postgresa |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1200` / `150` | parametry chunkowania |
| `DEFAULT_REGULATION_TYPE` / `DEFAULT_YEAR` | `sporting` / `2026` | domyślne wartości CLI ingestu |

Prawdziwy `.env` jest w `.gitignore` i nigdy nie wchodzi do obrazu
(wykluczony w `.dockerignore`).

### Podmiana dostawcy LLM

`LLM_PROVIDER=openai_compatible` obsługuje każde API zgodne z OpenAI
`/chat/completions` — OpenAI, OpenRouter, Groq, Together, DeepSeek, vLLM, Ollama.
Zmieniasz trzy zmienne, nie kod:

```env
LLM_PROVIDER=openai_compatible
LLM_API_BASE=https://openrouter.ai/api/v1
LLM_API_KEY=sk-...
LLM_MODEL=anthropic/claude-sonnet-4-5
```

Dostawca o innym protokole = nowa klasa implementująca `LLMClient`
([`backend/app/llm/base.py`](backend/app/llm/base.py)) plus wpis w `factory.py`.
Logika RAG nie wie, kto jest pod spodem.

#### Dwie rodziny modeli, dwa kształty payloadu

To nie jest kosmetyka — modele rozumujące **odrzucą** payload w starym kształcie
(HTTP 400). Dlatego kształt jest konfiguracją, nie gałęzią w kodzie
([`_build_payload`](backend/app/llm/openai_compatible.py)):

| | rozumujące (`gpt-5*`, `o*`) | klasyczne (`gpt-4o-mini`, Ollama, vLLM) |
|---|---|---|
| `LLM_TOKEN_PARAM` | `max_completion_tokens` | `max_tokens` |
| `LLM_TEMPERATURE` | *(puste — parametr odrzucany)* | `0.0` |
| `LLM_EXTRA_PARAMS` | `{"reasoning_effort":"minimal","verbosity":"low"}` | `{}` |

U modeli rozumujących `LLM_MAX_TOKENS` obejmuje **także niewidoczne tokeny
rozumowania**, płatne jak wyjście. Za niska wartość kończy się odpowiedzią pustą,
nie krótszą — klient wykrywa ten przypadek i zwraca jawny błąd z `finish_reason`
i `usage` zamiast udawać, że regulacje nie zawierają odpowiedzi.

#### Strojenie retrievalu pod rozmiar korpusu

`RETRIEVAL_CANDIDATES` — nie `RETRIEVAL_TOP_K` — decyduje, czy właściwy fragment
w ogóle ma szansę się pojawić. `TOP_K` wybiera tylko spośród kandydatów.

Zmierzone na prawdziwym regulaminie 2026 (664 chunki), pytanie
„Jak działa kara pięciu sekund?":

| `CANDIDATES` | `TOP_K` | wynik |
|---|---|---|
| 20 | 3 | artykuł o karach (B1.9.6) **nie trafia do kandydatów** → odmowa |
| 60 | 6 | B1.9.6 na **1. miejscu** → odpowiedź z cytatem |

Wartości `20 / 3` wystarczały dla korpusu demo (10 chunków). Skaluj je z rozmiarem
bazy — koszt rośnie liniowo z `TOP_K`, a `CANDIDATES` kosztuje tylko czas
zapytania do Postgresa.

> **Ścieżka full-text nie działa dla pytań po polsku.** Korpus i słownik
> `FTS_LANGUAGE=english` są angielskie, więc `websearch_to_tsquery` nie dopasuje
> polskich słów. Dla pytań PL retrieval jest faktycznie wektorowy — stąd tym
> większe znaczenie `CANDIDATES`. Hybryda działa w pełni dla pytań po angielsku.

#### Koszt zapytania — zmierzony

Pomiar na `gpt-5-nano` ($0.05 / $0.40 za 1M), `RETRIEVAL_TOP_K=3`,
`reasoning_effort=minimal`, fragmenty demo:

| | tokeny wejścia | tokeny wyjścia |
|---|---|---|
| pełna odpowiedź z cytatami | 735 | 162 |
| odmowa („Nie znajduje tego…") | 735–748 | 17 |
| **średnio (4 zapytania)** | **741** | **53** |

Daje to **$0.000058 za zapytanie** — ok. **$0.006 za 100 pytań**. Wejście
zdominowane jest przez prompt systemowy (~450 tokenów), stały niezależnie od
pytania. Każde wywołanie loguje faktyczne zużycie:
`LLM gpt-5-nano: 735 tokenow wejscia, 162 wyjscia`.

Największe dźwignie kosztu, w kolejności: `RETRIEVAL_TOP_K` (rośnie liniowo
z rozmiarem chunków — realne fragmenty regulaminu są ~4× dłuższe od demo),
`reasoning_effort`, `LLM_MAX_TOKENS`.

### Podmiana modelu embeddingów

`EMBEDDING_MODEL` + `EMBEDDING_DIM` w `.env`, potem ponowny ingest na czystej
bazie. Aplikacja porównuje wymiar zadeklarowany z faktycznym wymiarem modelu
**i** z typem kolumny w bazie — rozjazd kończy się czytelnym błędem przy starcie,
a nie zagadkowym błędem przy pierwszym zapytaniu.

---

## Deployment

Ten sam obraz i te same zmienne środowiskowe idą na **Render** albo **Railway**
z zarządzanym Postgresem z rozszerzeniem pgvector. **Zero zmian w kodzie i zero
zmian w Dockerfile.**

1. Wystaw zarządzanego Postgresa z pgvector i skopiuj jego connection string.
2. Utwórz usługę z tego repo (build z `Dockerfile`).
3. W panelu platformy wklej te same zmienne co w `.env`, podmieniając wartości:
   - `DATABASE_URL` → connection string zarządzanej bazy (`postgres://` jest
     automatycznie normalizowane do `postgresql://`),
   - `LLM_PROVIDER=openai_compatible`, `LLM_API_KEY` → prawdziwy klucz,
   - `PORT` → **nie ustawiaj**, platforma wstrzyknie go sama;
     `CMD` czyta `${PORT:-8000}`,
   - `POSTGRES_*` → nie ustawiasz wcale, dotyczą wyłącznie lokalnego kontenera `db`.
4. Healthcheck platformy skieruj na `GET /api/health`.
5. Ingest odpal jednorazowo jako zadanie w tym samym obrazie:
   `python -m ingest --pdf ... --regulation-type sporting --year 2026`.

Rozszerzenie `vector` tworzy się przy starcie (`CREATE EXTENSION IF NOT EXISTS`).
Na zarządzanym Postgresie wymaga to uprawnień do instalacji rozszerzeń — Render
i Railway je dają; jeśli Twój dostawca nie daje, wykonaj `CREATE EXTENSION vector;`
raz ręcznie i zostaw resztę migracji aplikacji.

---

## Świadome ograniczenia szkieletu

- **Reranking** — tylko kontrakt (`Reranker` + `NoopReranker`) i miejsce wpięcia
  w `retrieval.search()`. Nie zaimplementowany.
- **Ingest całego regulaminu** — szkielet demonstruje przepływ na kilku
  fragmentach lub jednym PDF-ie.
- **Chunker** rozpoznaje numerację artykułów heurystyką (regex na początku
  linii). Na realnym PDF-ie FIA zweryfikuj wynik przez `--dry-run` przed pełnym
  ingestem.
- **Fragmenty demo** (`ingest/samples/`) to skrócone parafrazy typowych zapisów
  regulaminu; numery artykułów i stron są ilustracyjne, nie odwzorowują wiernie
  oficjalnego dokumentu.
- **PDF-y skanowane** nie są obsługiwane — brak OCR, ingest kończy się jawnym
  błędem zamiast po cichu ładować pustki.
- Brak autentykacji, historii rozmowy, streamingu odpowiedzi i migracji
  wersjonowanych (Alembic).
