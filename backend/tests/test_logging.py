"""Tests for centralized logging configuration and secret redaction."""

import logging
import re

import pytest

from app.core.config import Settings, get_settings
from app.core.logging import (
    CONSOLE_HANDLER_NAME,
    configure_logging,
    get_logger,
    resolve_log_level,
)


def test_resolve_log_level_for_dev_prod_and_override() -> None:
    """Verify log levels resolve appropriately for development, production, and overrides."""
    dev_settings = Settings(_env_file=None, environment="development", debug=False)
    prod_settings = Settings(_env_file=None, environment="production", debug=False)
    prod_debug_settings = Settings(_env_file=None, environment="production", debug=True)
    override_settings = Settings(_env_file=None, environment="production", log_level="warning")

    assert resolve_log_level(dev_settings) == logging.DEBUG
    assert resolve_log_level(prod_settings) == logging.INFO
    assert resolve_log_level(prod_debug_settings) == logging.DEBUG
    assert resolve_log_level(override_settings) == logging.WARNING


def test_resolve_log_level_rejects_invalid_level() -> None:
    """Verify invalid NIRA_LOG_LEVEL raises ValueError."""
    invalid_settings = Settings(_env_file=None, log_level="VERBOSE")

    with pytest.raises(ValueError, match="Invalid log level"):
        resolve_log_level(invalid_settings)


def test_configure_logging_is_idempotent_and_formats_consistently(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify logging configures once and formats timestamp, level, logger, and message."""
    dev_settings = Settings(_env_file=None, environment="development", debug=True)
    try:
        configure_logging(dev_settings, force=True)
        configure_logging(dev_settings)

        root_logger = logging.getLogger()
        nira_handlers = [
            h for h in root_logger.handlers if getattr(h, "name", None) == CONSOLE_HANDLER_NAME
        ]
        assert len(nira_handlers) == 1
        assert root_logger.level == logging.DEBUG

        logger = get_logger("nira.test.format")
        logger.info("Service initialized")

        captured = capsys.readouterr()
        assert re.search(
            r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| INFO\s+\| nira\.test\.format \| Service initialized",
            captured.out,
        )
    finally:
        configure_logging(get_settings(), force=True)


def test_logging_redacts_secrets_and_tokens(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify API keys, tokens, passwords, and bearer credentials are scrubbed from logs."""
    dev_settings = Settings(_env_file=None, environment="development", debug=True)
    try:
        configure_logging(dev_settings, force=True)
        logger = get_logger("nira.test.redaction")

        logger.info(
            "Connecting with api_key=sk-live-98765 token=tok-abc-123 password=mysecretpass"
        )
        logger.warning("Header Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig")
        try:
            raise RuntimeError("Upstream failed with auth_token=super-secret-token")
        except RuntimeError:
            logger.exception("External call failed")

        captured = capsys.readouterr()
        assert "sk-live-98765" not in captured.out
        assert "tok-abc-123" not in captured.out
        assert "mysecretpass" not in captured.out
        assert "eyJhbGciOiJIUzI1NiJ9.payload.sig" not in captured.out
        assert "super-secret-token" not in captured.out
        assert "[REDACTED]" in captured.out
    finally:
        configure_logging(get_settings(), force=True)

