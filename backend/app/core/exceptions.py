"""Custom application exceptions and global FastAPI exception handlers."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger
from app.schemas.error import ErrorDetail, ErrorResponse

logger = get_logger("nira.exceptions")

_HTTP_422_STATUS = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)


class NiraException(Exception):
    """Base exception for expected domain and application errors."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "APPLICATION_ERROR"
    message: str = "An application error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        details: list[dict[str, Any]] | dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details
        super().__init__(self.message)


class BadRequestException(NiraException):
    """Raised when a client sends an invalid request."""

    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "BAD_REQUEST"
    message = "The request could not be processed."


class UnauthorizedException(NiraException):
    """Raised when authentication is missing or invalid."""

    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "UNAUTHORIZED"
    message = "Authentication is required."


class ForbiddenException(NiraException):
    """Raised when a caller lacks permission for an operation."""

    status_code = status.HTTP_403_FORBIDDEN
    error_code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


class NotFoundException(NiraException):
    """Raised when a requested resource does not exist."""

    status_code = status.HTTP_404_NOT_FOUND
    error_code = "NOT_FOUND"
    message = "The requested resource was not found."


class ConflictException(NiraException):
    """Raised when a request conflicts with current resource state."""

    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"
    message = "The request conflicts with existing state."


class ExternalServiceException(NiraException):
    """Raised when an upstream integration fails."""

    status_code = status.HTTP_502_BAD_GATEWAY
    error_code = "EXTERNAL_SERVICE_ERROR"
    message = "An external service error occurred."


class ServiceUnavailableException(NiraException):
    """Raised when a required backend dependency is temporarily unavailable."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "SERVICE_UNAVAILABLE"
    message = "The requested service is temporarily unavailable."


def _build_error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | dict[str, Any] | None = None,
) -> JSONResponse:
    """Create a consistent JSONResponse payload for any error."""
    payload = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details)
    ).model_dump()
    return JSONResponse(status_code=status_code, content=payload)


async def nira_exception_handler(request: Request, exc: NiraException) -> JSONResponse:
    """Handle expected NiraException errors without leaking stack traces."""
    log_fn = logger.error if exc.status_code >= 500 else logger.warning
    log_fn(
        "Application error on %s %s: code=%s status=%s message=%s",
        request.method,
        request.url.path,
        exc.error_code,
        exc.status_code,
        exc.message,
    )
    return _build_error_response(
        status_code=exc.status_code,
        code=exc.error_code,
        message=exc.message,
        details=exc.details,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Handle FastAPI request validation errors with sanitized details."""
    sanitized_errors = [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "message": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]
    logger.warning(
        "Validation error on %s %s (%d error(s))",
        request.method,
        request.url.path,
        len(sanitized_errors),
    )
    return _build_error_response(
        status_code=_HTTP_422_STATUS,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        details=sanitized_errors,
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Handle framework HTTP exceptions (such as 404/405) consistently."""
    logger.warning(
        "HTTP error on %s %s: status=%s detail=%s",
        request.method,
        request.url.path,
        exc.status_code,
        exc.detail,
    )
    return _build_error_response(
        status_code=exc.status_code,
        code="HTTP_ERROR",
        message=str(exc.detail) if exc.detail else "HTTP error occurred.",
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log unexpected server errors with stack trace and return a safe 500 response."""
    logger.exception(
        "Unhandled server exception on %s %s",
        request.method,
        request.url.path,
        exc_info=exc,
    )
    return _build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal server error occurred.",
    )


class UnhandledExceptionMiddleware:
    """Pure ASGI middleware catching unexpected exceptions even when debug=True."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def _send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, _send)
        except Exception as exc:
            if response_started:
                raise
            request = Request(scope, receive)
            response = await unhandled_exception_handler(request, exc)
            await response(scope, receive, send)


def register_exception_handlers(app: FastAPI) -> None:
    """Register all global exception handlers and safety middleware on the app."""
    app.add_middleware(UnhandledExceptionMiddleware)
    app.add_exception_handler(NiraException, nira_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
