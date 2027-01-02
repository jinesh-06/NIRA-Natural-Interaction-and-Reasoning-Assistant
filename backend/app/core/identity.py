"""Temporary request-scoped user identity resolution for personal memory.

NIRA does not yet have a full authentication system. To avoid a shared global
memory pool and to never confuse chat session IDs with user IDs, personal
memories are scoped by `user_id` resolved from the `X-NIRA-User-ID` HTTP header.

When the header is omitted in local single-user development, requests fall back
to `DEFAULT_DEV_USER_ID`. Replace `get_current_user_id` with real verified
token/session identity once authentication is introduced.
"""

import re

from fastapi import Header

from app.core.exceptions import BadRequestException

USER_ID_HEADER = "X-NIRA-User-ID"
DEFAULT_DEV_USER_ID = "default-user"
_MAX_USER_ID_LENGTH = 120
_USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:@-]+$")


def normalize_user_id(raw_user_id: str | None) -> str:
    """Validate and normalize a user identifier, falling back for dev omitted header."""
    if raw_user_id is None:
        return DEFAULT_DEV_USER_ID

    cleaned = raw_user_id.strip()
    if not cleaned:
        raise BadRequestException(
            "User ID header cannot be empty.",
            error_code="INVALID_USER_ID",
        )
    if len(cleaned) > _MAX_USER_ID_LENGTH or not _USER_ID_PATTERN.fullmatch(cleaned):
        raise BadRequestException(
            "Invalid user identifier format.",
            error_code="INVALID_USER_ID",
        )
    return cleaned


def get_current_user_id(
    x_nira_user_id: str | None = Header(default=None, alias=USER_ID_HEADER),
) -> str:
    """FastAPI dependency returning the scoped user ID for the current request."""
    return normalize_user_id(x_nira_user_id)
