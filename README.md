# Product Catalog Normalizer, Harvester & Hybrid Search

Recruitment task solution (Python Developer, AI/RAG track). Normalizes a messy
multi-manufacturer product catalog, merges in a manufacturer HTML snapshot, and
exposes a hybrid (exact + semantic) search API with a small React frontend.

The original task brief lives at [tmp/README.md](tmp/README.md) (Polish, not part of
the deliverable — kept for reference, git-ignored). Source data is in
[sources/](sources/) and is used unmodified.

## Architecture

```mermaid
flowchart LR
    CSV["Data_katalog_probka.csv"] --> LOAD["load_catalog.py\n(parse + dedup)"]
    HTML["Data_producent_novagen_snapshot.html"] --> HARVEST["harvest_novagen.py\n(typo-tolerant SKU match)"]
    LOAD --> DB[(Postgres + pgvector)]
    HARVEST --> DB
    DB --> EMB["build_embeddings.py\n(local embeddings +\ncategory zero-shot)"]
    EMB --> DB
    DB --> API["FastAPI\n/search /products"]
    API --> WEB["React frontend"]
```

- **Postgres + pgvector** is the only datastore (structured data and vectors together).
- **Embeddings** run locally via `sentence-transformers`
  (`paraphrase-multilingual-MiniLM-L12-v2`) — no external API calls, so the same setup
  works fully on-premise and handles the Polish text in the source data.
- **No Redis/Celery** in this pass (see [What I'd do differently](#what-id-do-differently-with-more-time)) —
  scope was deliberately kept tighter than a "full showcase" to stay focused on the
  task's actual requirements.

## Quick start

```bash
cp .env.example .env   # required — docker-compose reads Postgres credentials from this file
docker compose up --build -d
make ingest             # load_catalog.py -> harvest_novagen.py -> build_embeddings.py
```

`.env` is git-ignored and never committed — `docker-compose.yml` has no hardcoded
credentials, only `${VAR}` references that fail fast with a clear error if `.env` is
missing (see `.env.example` for the full list of variables).

- API: http://localhost:8000 (docs at `/docs`)
- Frontend: http://localhost:5173
- `make test` runs the backend pytest suite inside the container.

`make ingest` downloads the embedding model from Hugging Face on first run (cached in
the `hf_cache` volume afterwards) and takes a minute or so.

## 1. Normalization & schema

CSV fields land in a single `products` table (see
[backend/app/models.py](backend/app/models.py), migration
[0001_initial.py](backend/alembic/versions/0001_initial.py)):

| Raw field | Normalized to | Notes |
|---|---|---|
| `opakowanie` | `package_quantity` (numeric) + `package_unit` | `x50` / `50 rxn` / `50szt` / `50-pack` all become qty `50`; count-based unit tokens (`szt`, `rxn`, `reactions`, `test`, `pack`, `op`) normalize to `pcs`. Physical units (`kg`, `l`, `ml`, `g`) attached to reagent/kit rows are kept as-is and documented as source noise, not silently "fixed" — see [backend/app/parsing.py](backend/app/parsing.py). |
| `cena` | `price_amount` (numeric) + `price_currency` | Strips `zl`/`PLN` suffixes, comma decimals converted to dots, empty → `NULL`. Currency defaults to `PLN` (no other currency ever appears). |
| `kategoria` | `category` (canonical) + `category_raw` (original) | See [§4](#4-category-normalization). |
| `atrybuty_dodatkowe` | `attributes_tags` (array) + `attributes_raw` (original) | Comma-split free text mapped to a fixed set of English tags (`store_at_4c`, `protect_from_light`, `room_temperature`, `store_at_minus_20c`, `dry_ice_required_for_transport`, `shelf_life_12_months_from_production`). |
| `nr_katalogowy` | `catalog_number` (unique key) | Trimmed + uppercased; see dedup below. |

Every parser is pure and unit-tested against the actual ambiguous values found in the
CSV (see [backend/tests/test_parsing.py](backend/tests/test_parsing.py)).

## 2. Duplicate / near-duplicate catalog numbers

Loading `Data_katalog_probka.csv` (228 data rows) resolves to **214 canonical
products**, with **14 rows dropped/merged** — every decision logged to the
`ingestion_log` table (`stage='dedup'`) instead of applied silently. Rule, in order:

1. Group rows by a "base" catalog number — a suffix like `PO-10093A` or `BI-10220-1`
   is stripped (`catalog_number_base()` in [backend/app/parsing.py](backend/app/parsing.py)) to
   detect candidate duplicates, but the row content is still compared before merging
   (so a genuinely different product would never be silently merged just because of a
   similar-looking SKU).
2. Within a group, if two rows are **identical in every other field**, the later one is
   dropped as an exact duplicate (this covers both true repeated rows and the
   suffix-variant case, e.g. `PO-10093` / `PO-10093A`).
3. If rows differ, missing fields are filled from the other row (first-seen values win
   on genuine conflicts) and the conflict is logged for manual review.

Concrete examples from the actual run (`ingestion_log` after `load_catalog.py`):

- **Exact duplicate rows**, later occurrence dropped: `CH-10160`, `CH-10021`,
  `CH-10175`, `ME-10297`, `PO-10314`, `PO-10014`, `ME-10180`, `PO-10088`, `BI-10099`.
- **Suffix-variant duplicates** (same product, extra letter/dash appended to the SKU
  in a later row), normalized to the base catalog number: `PO-10093A` → `PO-10093`,
  `CH-10248A` → `CH-10248`, `BI-10220-1` → `BI-10220`, `BI-10282-1` (dup of `BI-10282`,
  itself dropped as identical).
- **Same catalog number, conflicting field**: `PO-10022` appears twice with the same
  name/manufacturer/category/package/price but a different `atrybuty_dodatkowe`
  (empty vs. a value) — the row with the extra info wins, nothing is discarded.

Why this design: dedup decisions on recruitment/demo data are inherently judgment
calls. Logging *what* was merged/dropped and *why* (rather than just picking one
silently) is what makes the decision auditable and correctable later — directly
addressing the "show how and why" requirement.

## 3. Mini-harvester (NovaGen HTML snapshot)

[backend/scripts/harvest_novagen.py](backend/scripts/harvest_novagen.py) parses the 11
product cards and merges them into `products` **by catalog number only** (never by
name, since names legitimately differ between the two sources). Actual run result:
9 of 11 cards matched an existing catalog row (1 via typo correction), 1 name
mismatch, 2 cards had no catalog counterpart.

- **SKU typo**: the snapshot has `data-sku="NO-103l6"` (lowercase "l" instead of "1").
  [backend/app/harvester.py](backend/app/harvester.py)'s `correct_typo_sku()` uses two
  layers, both only ever accepting a correction if it resolves to **exactly one**
  known catalog number (ambiguous candidates are rejected, not guessed) — logged as
  `sku_typo_corrected`:
  1. A cheap look-alike-character shortlist (`l↔1`, `o↔0`, `i↔1`, `s↔5`, `b↔8`,
     `z↔2`) for the common OCR/typing confusions, without scanning the full catalog.
  2. A general edit-distance fallback (Damerau-Levenshtein with adjacent-transposition
     support, radius 1) against every known catalog number. This is what makes the
     approach generalize to typo shapes that can't be enumerated in advance —
     transpositions (`10136`→`10316`), missing/extra characters, or digit
     substitutions outside the look-alike table — rather than only the six
     hardcoded character pairs. See `test_correct_typo_sku_fixes_transposition_via_edit_distance_fallback`
     and neighboring tests in [test_harvester.py](backend/tests/test_harvester.py) for
     the shapes it now covers. At much larger catalog sizes the edit-distance scan is
     the part to watch — it's O(n) over known SKUs per unmatched card, so it'd want
     bucketing by prefix/length before scaling past tens of thousands of SKUs.
- **Name mismatch, same SKU**: `NO-10064` is `"Mix do PCR 2x"` in the catalog but
  `"Mix PCR 2x Universal"` in the snapshot. Matched by catalog number; the catalog
  name stays canonical (`name`), the harvester's name is kept separately
  (`name_harvester`) rather than overwriting or ignoring it. (Note: `NO-10246`
  `"Czytnik płytek ELISA"` vs. `"Czytnik plytek ELISA"` is *not* flagged as a mismatch —
  that's only a Polish-diacritics/ASCII spelling difference, handled by
  `names_differ()` folding out diacritics before comparing.)
- **Harvester-only items** (no CSV counterpart): `NO-10500` ("Nowość w ofercie" — new
  product) and `NO-99999` ("wycofywany z oferty" — discontinued) are inserted as new
  products with `source='harvester_only'` and `status` set to `'new'` /
  `'discontinued'` respectively (detected via a simple keyword check on the
  description), rather than being dropped.
- Most catalog rows have no harvester counterpart (the snapshot only covers ~11
  NovaGen SKUs) — expected, not an error; those rows simply keep `source='catalog'`.

## 4. Category normalization

All 19 distinct non-empty raw `kategoria` values map cleanly (verified by inspection)
onto 5 canonical categories via a static PL/EN synonym table
([backend/app/categories.py](backend/app/categories.py)), e.g. `"Plastiki lab."` /
`"Plastik laboratoryjny"` / `"Sprzet jednorazowy"` → `"Laboratory Plasticware"`.
This static map is a fast, precise lookup for known synonyms, not the sole
mechanism — it's deliberately dataset-specific and isn't expected to cover new raw
strings from a much larger/future catalog.

Any value the static map doesn't recognize — empty, or a genuinely new raw category
string never seen before — falls through to
[backend/scripts/build_embeddings.py](backend/scripts/build_embeddings.py)'s
**embedding zero-shot classification**: cosine similarity between the product's own
text embedding and each canonical category label's embedding, using the same local
model already required for search — no extra LLM/API dependency, fully offline. This
is what makes category assignment generalize to "a lot more products and
categories" without needing every future raw value hand-mapped in advance: any
text, known or not, gets classified by meaning rather than by exact-string lookup.
A product falls back to `"Uncategorized"` if the best match is below a confidence
threshold (0.35) rather than forcing a low-confidence guess. Every decision (mapped
or not) is logged with its confidence score (`ingestion_log.stage='category'`), so
it's auditable and can be corrected.

Actual result on this dataset: 170 static-map, 44 confidently classified, 2 left as
`Uncategorized` (their product text was too sparse — e.g. `"Probowki Eppendorf
1.5ml"` with no harvested description — to clear the threshold; a known, logged
limitation rather than a silent misclassification).

## 5. Hybrid search & relevance scoring

`GET /search?q=&manufacturer=&category=&limit=` ([backend/app/search.py](backend/app/search.py)):

1. **Exact path**: case-insensitive catalog-number match → `score=1.0`,
   `reason="Exact catalog number match for '...'"`.
2. **Semantic path**: pgvector cosine similarity between the query embedding and each
   product's embedding (built from name + category + package + attributes +
   harvested description/specs), optionally filtered by manufacturer/category.
   Skipped when the query is itself catalog-number-shaped and already had an exact
   hit (embedding a bare SKU produces meaningless similarity noise) — but still runs
   as a fallback if no exact match was found (e.g. an uncorrected typo).
3. If no query text is given, filters alone return a plain listing
   (`match_type="filter"`, `score=null`).

Every result carries a `score` **and** a human-readable `reason` (e.g. *"Semantic
similarity 0.80 to 'kit do izolacji RNA z krwi', based on the product's name,
category, package/attributes and (when available) harvested description. (filtered
by manufacturer=NovaGen Labs)"*) — not just a bare number.

## 6. Interface

- HTTP API (FastAPI, `/docs` for interactive schema) — satisfies the "CLI or HTTP
  endpoint" requirement.
- A minimal React (Vite + TS) frontend on top of it, showing filters and the
  score/reason for each result, mainly to demonstrate frontend skills — not
  separately required by the brief.

## Job-ad requirements → where they're demonstrated

| Requirement | Where |
|---|---|
| Python 3.10+, FastAPI | `backend/app/main.py`, whole `backend/` package (Python 3.11) |
| Postgres — schema, queries, migrations | `backend/app/models.py`, `backend/alembic/versions/0001_initial.py` |
| Semantic search / embeddings / pgvector | `backend/app/embeddings.py`, `backend/app/search.py` |
| Scripts to fetch/process data (scraping) | `backend/scripts/load_catalog.py`, `backend/scripts/harvest_novagen.py` |
| Git — commit discipline | incremental, scoped commits (`git log --oneline`) |
| Polish embedding model nice-to-have | `paraphrase-multilingual-MiniLM-L12-v2` |
| On-premise nice-to-have | fully local embeddings, no external API calls, Docker Compose |

## What I'd do differently with more time

- **Redis + Celery** for a periodic re-harvest/re-embed job (the ad's "zadania
  cykliczne" nice-to-have) — deliberately dropped from this pass to keep scope tight;
  the ingestion scripts are already idempotent-ish building blocks for that.
- **Category classification**: batch the embedding calls (currently one `encode()`
  call per product) and consider a richer canonical-label description (a sentence
  per category, not just its name) to reduce the "Uncategorized" fallback rate.
- **Typo correction at scale**: bucket known catalog numbers by prefix/length before
  running the edit-distance fallback, so it stays fast when the catalog grows well
  beyond a few hundred SKUs; also consider promoting a raw category string to the
  static map automatically once its zero-shot confidence is consistently high, as a
  lightweight "learn over time" step.
- **Reranking**: a cross-encoder or LLM-based re-ranking pass on top of the pgvector
  shortlist for better relevance on ambiguous free-text queries.
- **Fuzzy near-duplicate detection** beyond the suffix-variant heuristic (e.g. trigram
  similarity on name+manufacturer) to catch duplicates that don't share a catalog
  number pattern at all.
- A proper CLI (`typer`/`click`) alongside the HTTP API, since the brief allowed
  either — skipped here since the API + frontend already cover it.

## Testing

```bash
make test            # pytest inside the backend container (parsing, dedup, harvester)
make test-frontend    # vitest + React Testing Library inside the frontend container
make lint             # ruff check inside the backend container
make lint-frontend    # eslint inside the frontend container
make audit-frontend   # npm audit inside the frontend container
```

47 backend unit tests cover the parsers, dedup resolution and harvester logic directly
against the ambiguous values documented above — no database required for these. Pytest
is configured to fail on any warning it doesn't explicitly recognize
(`backend/pytest.ini`'s `filterwarnings`), so the suite stays warning-free rather than
accumulating ignored noise over time.

9 frontend unit tests ([src/api.test.ts](frontend/src/api.test.ts),
[src/App.test.tsx](frontend/src/App.test.tsx)) cover the API client (query-string
building, error handling, graceful fallback on failed filter requests) and the main
`App` component (initial load, submitting a query + filter, error state, empty state)
using Vitest + React Testing Library with the real `fetch`/API layer mocked out.

The frontend is also linted with ESLint (`frontend/eslint.config.js`, flat config:
`typescript-eslint` recommended rules + `eslint-plugin-react-hooks` (rules-of-hooks /
exhaustive-deps) + `eslint-plugin-react-refresh`), and its dependency tree is checked
with `npm audit`. Both run in CI on every push/PR, mirroring `ruff check` on the
backend side.

## CI ([.github/workflows/ci.yml](.github/workflows/ci.yml))

Runs on every push/PR:

- **backend**: install deps, `ruff check`, `pytest` (no database needed — the unit
  tests exercise pure functions directly).
- **frontend**: `npm audit` (fails on moderate+ vulnerabilities), `npm run lint`
  (ESLint), `npm test` (Vitest + React Testing Library), then `npm run build`
  (`tsc -b` type-check + Vite build).
- **docker**: builds both images with Buildx (validates the Dockerfiles on every PR);
  on push to `main`/`master` it also pushes to `ghcr.io/<repo>/{backend,frontend}`
  using the built-in `GITHUB_TOKEN` — no extra registry secrets to configure. Docker
  Hub is a drop-in alternative (swap the `docker/login-action` registry/credentials
  and tag prefix) if preferred.
