# NIRA Backend

Backend service for **NIRA (Natural Interaction and Reasoning Assistant)** — an AI-powered mobile voice assistant platform.

## Overview

The Week 1 backend foundation provides:

- Modular **FastAPI** application factory with startup/shutdown lifecycle management.
- Centralized **Pydantic Settings** environment configuration (`NIRA_*`).
- Structured centralized **logging** with automatic secret and database credential redaction.
- Global **exception handling** returning consistent JSON error envelopes without exposing internal tracebacks.
- **SQLAlchemy 2.x** database foundation (`User`, `Caller`, `CallRecord`, `Conversation`) and **Alembic** migration setup.
- Application-level **Assistant ON/OFF control API** (`/api/v1/assistant/*`) and **health check** (`/health`).

## Technology Stack

- **Language:** Python 3.14.6
- **Framework:** FastAPI
- **ASGI Server:** Uvicorn
- **ORM:** SQLAlchemy 2.x
- **Database & Driver:** PostgreSQL (`psycopg[binary]`)
- **Migrations:** Alembic
- **Configuration:** Pydantic Settings (`pydantic-settings`)
- **Package Manager:** `uv`
- **Testing:** Pytest + HTTPX

## Prerequisites

- **Python 3.14.6** (matching `.python-version`)
- **[uv](https://docs.astral.sh/uv/)** package manager
- **PostgreSQL 14+** (optional for running `/health`, `/api/v1/assistant/*`, and the automated test suite; required when running Alembic migrations against PostgreSQL)

## Project Structure

```text
backend/
├── alembic/
│   ├── env.py                 # Alembic environment wired to Base.metadata and NIRA_DATABASE_URL
│   └── versions/              # Database migration revisions
├── alembic.ini                # Alembic configuration
├── app/
│   ├── main.py                # FastAPI application factory, lifespan, and entry point
│   ├── api/
│   │   └── routes/
│   │       ├── assistant.py   # Assistant ON/OFF control endpoints
│   │       └── health.py      # Health check endpoint
│   ├── core/
│   │   ├── assistant_state.py # In-memory application-level assistant state store
│   │   ├── config.py          # Pydantic Settings environment configuration
│   │   ├── exceptions.py      # Custom exceptions and global exception handlers
│   │   └── logging.py         # Centralized logging with secret redaction
│   ├── database/
│   │   ├── base.py            # SQLAlchemy 2.x DeclarativeBase and mixins
│   │   ├── session.py         # Lazy engine, SessionLocal, and get_db dependency
│   │   └── models/            # ORM models (User, Caller, CallRecord, Conversation)
│   ├── schemas/
│   │   ├── assistant.py       # Assistant status response schema
│   │   └── error.py           # Standardized error response schemas
│   └── services/
│       └── assistant_service.py # Assistant state coordination service
├── docs/
│   └── mobile_integration.md  # Android / mobile API integration guide
├── tests/
│   ├── test_assistant.py      # Assistant ON/OFF API and state isolation tests
│   ├── test_config.py         # Settings and environment override tests
│   ├── test_database.py       # Models, relationships, session, and migration tests
│   ├── test_exceptions.py     # Global exception handler tests
│   ├── test_health.py         # Health endpoint tests
│   ├── test_integration.py    # End-to-end backend integration tests
│   └── test_logging.py        # Centralized logging and redaction tests
├── .env.example               # Example environment configuration
├── .python-version
├── pyproject.toml
└── uv.lock
```

## Installation & Setup

Run all commands from the `backend/` directory:

```powershell
# 1. Create local environment file from example (backend/.env is ignored by Git)
Copy-Item .env.example .env

# 2. Install dependencies into the virtual environment
uv sync
```

## Environment Configuration

Settings in [app/core/config.py](app/core/config.py) load from `backend/.env` and process environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `NIRA_APP_NAME` | `NIRA` | Application title reported in OpenAPI and `/health` |
| `NIRA_APP_VERSION` | `0.1.0` | Application semantic version |
| `NIRA_ENV` | `development` | Runtime environment (`development`, `production`, etc.) |
| `NIRA_DEBUG` | `false` (`true` in `.env.example`) | Debug mode flag |
| `NIRA_LOG_LEVEL` | `None` | Optional log level override (`DEBUG` in dev, `INFO` in prod when unset) |
| `NIRA_API_PREFIX` | `/api/v1` | URL prefix for versioned API routers |
| `NIRA_CORS_ORIGINS` | Expo Web localhost origins | Allowed CORS origins (comma-separated or JSON list) |
| `NIRA_DATABASE_URL` | `None` | PostgreSQL connection URL (e.g., `postgresql+psycopg://user:password@localhost:5432/nira`) |

> [!NOTE]
> Never commit `backend/.env` or real credentials. Missing optional variables (including `NIRA_DATABASE_URL`) do not block application startup.

## Database Migrations (Alembic)

Set `NIRA_DATABASE_URL` in `backend/.env` to point to a running PostgreSQL database, then run:

```powershell
# Apply all migrations up to latest revision
uv run alembic upgrade head

# Check current applied revision
uv run alembic current

# Generate a new migration after model changes
uv run alembic revision --autogenerate -m "describe_change"

# Roll back the most recent migration
uv run alembic downgrade -1

# Preview PostgreSQL SQL offline without a live connection
uv run alembic upgrade head --sql
```

## Starting the Backend

From `backend/`:

```powershell
# Local development (loopback only)
uv run uvicorn app.main:app --reload

# Local LAN testing (for physical mobile devices on a trusted Wi-Fi network)
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs`.

## API Endpoints

### Health Check

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service liveness and non-sensitive application metadata |

**Example Response (`200 OK`):**

```json
{
  "status": "ok",
  "app": "NIRA",
  "version": "0.1.0",
  "environment": "development"
}
```

### Assistant Control API

> [!NOTE]
> The Assistant Control endpoints manage **application-level in-memory state only**. Activating the assistant does not connect to telephony providers, persist across server restarts, or answer real telephone calls.

All assistant routes are mounted under `NIRA_API_PREFIX` (default `/api/v1`):

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/v1/assistant/status` | Retrieve current application-level assistant status |
| `POST` | `/api/v1/assistant/activate` | Set assistant state to `active` (idempotent) |
| `POST` | `/api/v1/assistant/deactivate` | Set assistant state to `inactive` (idempotent) |

**Active (`200 OK`):**

```json
{
  "is_active": true,
  "status": "active",
  "message": "NIRA assistant is active",
  "updated_at": "2026-12-04T15:42:20.123456Z"
}
```

**Inactive (`200 OK`):**

```json
{
  "is_active": false,
  "status": "inactive",
  "message": "NIRA assistant is inactive",
  "updated_at": "2026-12-04T15:42:20.123456Z"
}
```

### Testing via Swagger UI

1. Start the server: `uv run uvicorn app.main:app --reload`
2. Open `http://127.0.0.1:8000/docs`.
3. Under **assistant**, execute `GET /api/v1/assistant/status`, `POST /api/v1/assistant/activate`, `GET /api/v1/assistant/status`, and `POST /api/v1/assistant/deactivate`.

## Running Tests

The automated test suite does not require a running PostgreSQL server:

```powershell
uv sync
uv run pytest -v
```

## Mobile Integration

See the [Android / Mobile Integration Guide](docs/mobile_integration.md) for:

- API base URL configuration (`http://10.0.2.2:8000` for Android Emulator, `http://<HOST_LAN_IP>:8000` for physical devices)
- Expected request headers (`Accept: application/json`)
- Full endpoint request/response examples and standardized error envelopes
- Connection troubleshooting and security guidelines
