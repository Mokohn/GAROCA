# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

GAROCA (GasRouteCalculator): a user photographs gas station receipts; the backend extracts the fuel purchase data (station, date, liters, price), stores it, and computes the route driven between fill-ups plus aggregate stats (spend, distance, time). Planned architecture: a local FastAPI + DuckDB backend on the user's own Windows machine/NAS (reached over LAN or Tailscale) and a thin native SwiftUI iOS client. Receipt extraction uses Claude vision with structured outputs (`client.messages.parse`); geocoding and routing use OpenRouteService.

**[docs/implementation_plan.md](docs/implementation_plan.md) is the source of truth for the target design**: module layout, endpoint table, auth flow, testing approach and build order. Read it before adding new modules. The repo is at build-order step 1–2: DB schema plus FastAPI skeleton, plus the `ocr/` package built ahead of order (see below). The other planned packages (`auth/`, `models/`, `routing/`, `storage/`, the `*_repo.py` files) don't exist yet. `api/deps.py`, `routes/auth.py` and `routes/me.py` are empty placeholders. `config.py` defines `ProjectSettings` (read from `.env`: `anthropic_api_key`, `claude_model_id`) behind a cached `get_settings()`.

## Receipt extraction (`ocr/`, built on branch `llm_extraction`)

Receipt extraction exists ahead of the plan's build order, outside the API. It is not wired into `POST /me/receipts` yet; that happens in build step 4.

- `ocr/schema.py`: `ExtractedReceiptData`, the structured-output schema. Per-field rules live in `Field(description=...)`. `receipt_date_raw` and `country_code` have no DB column and survive only in `raw_llm_response`.
- `ocr/prompts.py`: `SYSTEM_PROMPT` (task-wide rules: null instead of guessing, fuel line only, country-based date convention) and `build_user_prompt(default_country)`. Prompt text only, no SDK calls.
- `ocr/client.py`: `extract(image_bytes, media_type, *, default_country, client)` sends the image via **structured outputs** (`client.messages.parse(..., output_format=ExtractedReceiptData)`) and returns `response.parsed_output`; raises `ExtractionError` on any `stop_reason` other than `end_turn`. Do not use forced tool-use (`tool_choice` of type `tool`/`any`): current models such as Claude Opus 5.5 reject it with a 400.
- `ocr/service.py`: `process_receipt(conn, receipt_id, *, client)` and `process_uploaded(conn, *, client)` read `image_path` (relative to the repo root), set `status` to `needs_review` and fill the `receipts` columns (including `field_confidence` and `raw_llm_response`) on success, or `failed` with `error_message` on error. `uv run python -m garoca.ocr.service` processes every `uploaded` receipt in `data/garoca.db` with real API calls; don't run it while the server holds the DB.
- `client=` is the injection point for a fake Anthropic client; `tests/ocr/test_service.py` shows the pattern (fake client, stubbed `get_settings`, in-memory DuckDB).
- `helpers/upload_images.py` is a test-data script: it creates a test profile and vehicle, then inserts every `*.JPG` under `data/receipts/` into `app.receipts` with `status='uploaded'`. Example receipt photos are gitignored (`*.JPG`).
- `tests/proto_extract.py` is a manual script that calls the real API on one receipt photo. It is not a pytest test (no `test_` prefix) and costs money to run.

## Commands

Uses `uv`, with Python 3.12 (see `.python-version`).

```sh
uv sync                      # install deps, including the dev group
uv run fastapi dev           # dev server; entrypoint comes from [tool.fastapi] in pyproject.toml
uv run uvicorn garoca.api.app:app --host 0.0.0.0 --port 8000   # LAN-reachable (phone testing)
uv run pytest                # tests; layout is tests/ mirroring src/garoca/ (only tests/ocr/ so far)
uv run pytest path/to/test_file.py::test_name                  # a single test
uv add <pkg> / uv add --group dev <pkg>
```

The root `main.py` is leftover FastAPI tutorial scaffolding (`/items` routes) and is **not** the app. The real app is `src/garoca/api/app.py`.

## Architecture

- **Package**: `src/garoca`, built with hatchling. Inside the package, import it as `garoca.…`, not `src.garoca.…`.
- **App / lifespan** (`api/app.py`): one long-lived DuckDB connection opens in the lifespan handler and is stored on `app.state.db`. `create_database()` runs `schema.sql` on every startup, so all DDL must be idempotent (`CREATE … IF NOT EXISTS`). The plan has requests use `app.state.db.cursor()` through a `get_db()` dependency in `api/deps.py`. Only the FastAPI process should open the DB file.
- **Routers** (`api/routes/*.py`): each module exposes `router = APIRouter()` and is mounted in `app.py` with a prefix (`/health`, `/auth`, `/me`). Only `health` is mounted right now. The `auth` and `me` mounts are commented out until those modules define `router`, because mounting them now makes the app fail to import. Define paths relative to the prefix: `health.py` currently uses `@router.get("/health")`, which makes the endpoint resolve to `/health/health`. All `/me/...` routes must resolve the profile from the bearer token (`get_current_profile`) and never from a client-supplied id. Any `vehicle_id` must be checked to belong to that profile, returning 404 if not.
- **DB** (`db/`): `connection.py` and `schema.py` find their files by walking four parents up from `__file__` to the repo root. The DB file is `data/garoca.db`; it is gitignored, and the `data/` directory isn't tracked, so it must exist before startup. The schema in `db/schema.sql` is hand-written. All tables live in the `app` schema, so qualify table names (`app.receipts`) or run `USE app` first. Running `python -m garoca.db.schema` creates the DB file for local testing; that entry point is temporary. The schema differs slightly from the plan in a few places:
  - `sessions` has a `UUID id` PK, with `token` as `UNIQUE`.
  - `receipts.id` has **no default**, so generate the UUID in Python.
  - `receipts.profile_id` is intentionally denormalized, so every query can filter with a single `WHERE profile_id = ?`.
  - Only receipts with `is_user_confirmed` count toward stats and the route.
  - `geocode_cache` and `route_cache` are shared across profiles.
- **Diagrams**: `diagrams/` holds the ERD (`garoca_db_schema.png`, `garoca_db_raw.json`) and the flow diagram (`garoca_flows.drawio`). Update them when the schema or flows change.

## Conventions from the plan

- Tests must never call real paid APIs. Fake the Anthropic client and stub ORS with `respx`. Mark any test that deliberately hits a real API as `@pytest.mark.integration`.
- Hash passwords with `bcrypt` directly. Generate tokens with `secrets.token_urlsafe(32)`. Keep model IDs, API keys and session TTL in `config.py` (pydantic-settings, `.env` gitignored).
- Upload and extraction stay synchronous for v1, with no job queue. Skip CORS, since the client is native.
