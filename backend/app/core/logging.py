"""Centralized logging configuration for the NIRA backend."""

import logging
import re
import sys

from app.core.config import Settings, get_settings

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
CONSOLE_HANDLER_NAME = "nira_console"

_VALID_LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}

_BEARER_PATTERN = re.compile(r"(?i)\b(Bearer)\s+(\S+)")
_DB_URL_CREDS_PATTERN = re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^:/\s]+:)([^@/\s]+)(@)")
_SECRET_KV_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|token|auth[_-]?token|password|passwd|secret|secret[_-]?key|"
    r"access[_-]?token|refresh[_-]?token|database[_-]?url|authorization)"
    r"(\s*[=:]\s*)(?!Bearer\b)([^\s,;\"']+|\"[^\"]*\"|'[^']*')"
)


def redact_sensitive_text(text: str) -> str:
    """Mask secret values in log strings before emission."""
    masked = _BEARER_PATTERN.sub(r"\1 [REDACTED]", text)
    masked = _DB_URL_CREDS_PATTERN.sub(r"\1[REDACTED]\3", masked)
    return _SECRET_KV_PATTERN.sub(r"\1\2[REDACTED]", masked)


class SensitiveDataFilter(logging.Filter):
    """Logging filter that redacts common secret patterns from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Sanitize record message and formatted arguments without dropping the record."""
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    key: redact_sensitive_text(val) if isinstance(val, str) else val
                    for key, val in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
        return True


class RedactingFormatter(logging.Formatter):
    """Log formatter that redacts sensitive values across messages and tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        """Format the record and scrub any sensitive values from the output."""
        return redact_sensitive_text(super().format(record))


def resolve_log_level(settings: Settings) -> int:
    """Determine the numeric logging level from settings."""
    if settings.log_level:
        candidate = settings.log_level.strip().upper()
        level_mapping = logging.getLevelNamesMapping()
        if candidate in _VALID_LOG_LEVELS and candidate in level_mapping:
            return level_mapping[candidate]
        raise ValueError(
            f"Invalid log level '{settings.log_level}'. "
            f"Expected one of: {', '.join(sorted(_VALID_LOG_LEVELS))}."
        )

    if settings.environment.strip().lower() == "production" and not settings.debug:
        return logging.INFO
    if settings.debug or settings.environment.strip().lower() == "development":
        return logging.DEBUG
    return logging.INFO


def configure_logging(
    settings: Settings | None = None,
    *,
    force: bool = False,
) -> logging.Logger:
    """Configure root logging once with consistent formatting and secret redaction."""
    active_settings = settings or get_settings()
    level = resolve_log_level(active_settings)

    root_logger = logging.getLogger()
    existing_handler = next(
        (h for h in root_logger.handlers if getattr(h, "name", None) == CONSOLE_HANDLER_NAME),
        None,
    )

    if existing_handler is not None and not force:
        root_logger.setLevel(level)
        existing_handler.setLevel(level)
        for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            logging.getLogger(uvicorn_logger_name).setLevel(level)
        return logging.getLogger("nira")

    if existing_handler is not None and force:
        root_logger.removeHandler(existing_handler)

    handler = logging.StreamHandler(stream=sys.stdout)
    handler.name = CONSOLE_HANDLER_NAME
    handler.setLevel(level)
    handler.setFormatter(RedactingFormatter(fmt=LOG_FORMAT, datefmt=LOG_DATE_FORMAT))
    handler.addFilter(SensitiveDataFilter())

    root_logger.setLevel(level)
    root_logger.addHandler(handler)

    for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(uvicorn_logger_name).setLevel(level)

    return logging.getLogger("nira")


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger under the NIRA hierarchy."""
    return logging.getLogger(name)
