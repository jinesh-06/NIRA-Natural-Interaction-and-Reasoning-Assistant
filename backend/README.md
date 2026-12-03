# NIRA Backend

FastAPI backend service for **NIRA (Natural Interaction and Reasoning Assistant)**.

## Project Structure

```text
backend/
├── app/
│   ├── main.py              # FastAPI application factory and entry point
│   ├── api/
│   │   └── routes/
│   │       └── health.py    # Health check router
│   ├── core/
│   │   └── config.py        # Environment-backed application settings
│   ├── schemas/             # Pydantic request/response schemas
│   ├── services/            # Business logic and reasoning services
│   └── database/            # Database models and session management
├── tests/
│   └── test_health.py       # Health endpoint tests
├── .python-version
├── pyproject.toml
└── uv.lock
```

## Getting Started

Run commands from the `backend/` directory using `uv`:

```powershell
# Install dependencies
uv sync

# Start the development server
uv run uvicorn app.main:app --reload

# Run tests
uv run pytest
```

## Configuration

Settings in `app/core/config.py` can be configured with environment variables:

- `NIRA_APP_NAME` (default: `NIRA Backend`)
- `NIRA_APP_VERSION` (default: `0.1.0`)
- `NIRA_ENV` (default: `development`)
- `NIRA_DEBUG` (default: `false`)
- `NIRA_API_PREFIX` (default: `""`)

