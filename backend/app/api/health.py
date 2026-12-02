from fastapi import APIRouter, Request

from app.schemas.health import Health

router = APIRouter()


@router.get("/health", response_model=Health, tags=["system"])
def health(request: Request) -> Health:
    """Report process liveness and whether a workspace host was supplied."""
    configured_host = request.app.state.settings.databricks_host
    return Health(databricks="unverified" if configured_host else "unconfigured")
