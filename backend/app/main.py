from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router
from app.core.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the local API without opening database or network connections."""
    config = settings or Settings()
    app = FastAPI(title="DataGuard", version="0.1.0")
    app.state.settings = config
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET"],
        allow_headers=["Accept"],
    )
    app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
