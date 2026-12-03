from contextlib import asynccontextmanager
from threading import RLock

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router
from app.core.config import Settings
from app.api import auth, datasets, observability, pipelines, remediation, reports, rules, settings as preferences
from app.core.http import RequestLimit, install_handlers
from app.database.connection import metadata_engine
from app.integrations.databricks.client import Remote
from app.services.scheduler import start_scheduler


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the local API without opening database or network connections."""
    config = settings or Settings()
    @asynccontextmanager
    async def lifespan(app):
        worker = start_scheduler(app) if config.schedule_enabled else None
        yield
        if worker:
            worker[0].set()
            worker[1].join(timeout=2)
        app.state.engine.dispose()

    app = FastAPI(title="DataGuard", version="0.3.0", lifespan=lifespan)
    app.state.settings = config
    app.state.engine = metadata_engine(config.database_url)
    app.state.remote = Remote(config)
    app.state.run_lock = RLock()
    install_handlers(app)
    app.add_middleware(RequestLimit,maximum=config.upload_limit_bytes+1024*1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET","POST","PUT","PATCH","DELETE"],
        allow_headers=["Accept","Authorization","Content-Type","Idempotency-Key"],
    )
    app.include_router(router, prefix="/api/v1")
    for module in (auth,datasets,pipelines,rules,reports,remediation,preferences,observability):
        app.include_router(module.router,prefix="/api/v1")
    return app


app = create_app()
