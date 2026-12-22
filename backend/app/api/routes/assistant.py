"""Assistant ON/OFF control API endpoints."""

from fastapi import APIRouter, Depends, status

from app.schemas.assistant import AssistantStatusResponse
from app.schemas.error import ErrorResponse
from app.services.assistant_service import AssistantService, get_assistant_service

router = APIRouter(
    prefix="/assistant",
    tags=["assistant"],
    responses={
        status.HTTP_500_INTERNAL_SERVER_ERROR: {
            "model": ErrorResponse,
            "description": "Unexpected internal server error",
        }
    },
)


@router.get(
    "/status",
    response_model=AssistantStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get assistant status",
    description=(
        "Return the current application-level ON/OFF state of the NIRA assistant. "
        "This tracks in-memory application state only and does not reflect or control "
        "live telephony call handling."
    ),
)
def get_assistant_status(
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantStatusResponse:
    """Return the current application-level assistant status."""
    return service.get_status()


@router.post(
    "/activate",
    response_model=AssistantStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Activate assistant",
    description=(
        "Set the NIRA assistant application state to active. Repeated calls are "
        "idempotent and return the current active state. Does not initiate or answer "
        "telephony calls."
    ),
)
def activate_assistant(
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantStatusResponse:
    """Activate the NIRA assistant at the application level."""
    return service.activate()


@router.post(
    "/deactivate",
    response_model=AssistantStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Deactivate assistant",
    description=(
        "Set the NIRA assistant application state to inactive. Repeated calls are "
        "idempotent and return the current inactive state. Does not terminate or "
        "manage live telephony calls."
    ),
)
def deactivate_assistant(
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantStatusResponse:
    """Deactivate the NIRA assistant at the application level."""
    return service.deactivate()

