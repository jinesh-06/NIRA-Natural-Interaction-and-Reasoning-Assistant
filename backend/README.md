# NIRA Backend

FastAPI backend service for **NIRA (Natural Interaction and Reasoning Assistant)**.

## Project Structure

```text
backend/
├── alembic/                 # Alembic migration environment and revisions
├── alembic.ini              # Alembic configuration
├── app/
│   ├── main.py              # FastAPI application factory, lifespan, and entry point
│   ├── api/
│   │   └── routes/
│   │       ├── assistant.py # Assistant ON/OFF control endpoints
│   │       └── health.py    # Health check router
│   ├── core/
│   │   ├── assistant_state.py # In-memory application-level assistant state store
│   │   ├── config.py        # Pydantic Settings environment configuration
│   │   ├── exceptions.py    # Custom exceptions and global exception handlers
│   │   └── logging.py       # Centralized logging with secret redaction
│   ├── database/
│   │   ├── base.py          # SQLAlchemy 2.x DeclarativeBase and mixins
│   │   ├── session.py       # Lazy engine, SessionLocal, and get_db dependency
│   │   └── models/          # ORM models (User, Caller, CallRecord, Conversation)
│   ├── schemas/
│   │   ├── assistant.py     # Assistant status response schema
│   │   └── error.py         # Standardized error response schemas
│   └── services/
│       └── assistant_service.py # Assistant state coordination service
├── docs/
│   └── mobile_integration.md # Android / mobile API integration guide
├── tests/
│   ├── test_assistant.py    # Assistant ON/OFF API and state isolation tests
│   ├── test_config.py       # Settings and environment override tests
│   ├── test_database.py     # Models, relationships, session, and migration tests
│   ├── test_exceptions.py   # Global exception handler tests
│   ├── test_health.py       # Health endpoint tests
│   ├── test_integration.py  # End-to-end backend integration tests
│   └── test_logging.py      # Centralized logging and redaction tests
├── .env.example             # Example environment configuration
├── .python-version
├── pyproject.toml
└── uv.lock
```

## Getting Started

Run commands from the `backend/` directory using `uv`:

```powershell
# Copy example environment configuration (ignored by Git)
Copy-Item .env.example .env

# Sync dependencies
uv sync

# Run database migrations (requires configured PostgreSQL NIRA_DATABASE_URL)
uv run alembic upgrade head

# Start the development server
uv run uvicorn app.main:app --reload

# Run tests
uv run pytest -v
```

## Configuration

Settings in `app/core/config.py` use `pydantic-settings` (`BaseSettings`) and load from `backend/.env` as well as process environment variables:

- `NIRA_APP_NAME` (default: `NIRA`)
- `NIRA_APP_VERSION` (default: `0.1.0`)
- `NIRA_ENV` (default: `development`)
- `NIRA_DEBUG` (default: `false`; `true` in `.env.example`)
- `NIRA_LOG_LEVEL` (optional override; defaults to `DEBUG` in development and `INFO` in production)
- `NIRA_API_PREFIX` (default: `/api/v1`)
- `NIRA_DATABASE_URL` (optional; PostgreSQL connection string such as `postgresql+psycopg://user:password@localhost:5432/nira`)

## Assistant Control API

> [!NOTE]
> The Assistant Control endpoints manage **application-level in-memory state only**. Activating the assistant does not connect to telephony providers, persist across server restarts, or answer real telephone calls.

All assistant routes are mounted under `NIRA_API_PREFIX` (default `/api/v1`):

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/v1/assistant/status` | Retrieve current application-level assistant status |
| `POST` | `/api/v1/assistant/activate` | Set assistant state to `active` (idempotent) |
| `POST` | `/api/v1/assistant/deactivate` | Set assistant state to `inactive` (idempotent) |

### Example Responses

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

1. Start the server from `backend/`:
   ```powershell
   uv run uvicorn app.main:app --reload
   ```
2. Open `http://127.0.0.1:8000/docs` in your browser.
3. Expand the **assistant** section:
   - Execute `GET /api/v1/assistant/status` to confirm the initial `inactive` state.
   - Execute `POST /api/v1/assistant/activate` to switch the state to `active`.
   - Execute `GET /api/v1/assistant/status` again to verify `is_active: true`.
   - Execute `POST /api/v1/assistant/deactivate` to return to `inactive`.

## Mobile Integration

See [docs/mobile_integration.md](docs/mobile_integration.md) for Android base URL setup (`10.0.2.2` for emulator, reachable LAN IP for physical devices), request headers, example payloads, error formats, and connection troubleshooting.
