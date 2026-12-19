"""FastAPI application.

uvicorn overhead.api.main:app --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import Engine

from ..config import Settings, get_settings
from ..db import init_db, make_engine
from ..orbits import get_ephemeris, get_timescale
from .routes import catalog, health, ml, passes, stats
from .store import DataStore

log = logging.getLogger("overhead.api")


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = engine or make_engine(settings.sqlalchemy_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Warm up the things the first request would otherwise pay for.
        get_timescale()
        get_ephemeris()
        try:
            init_db(engine)
        except Exception as exc:  # start anyway; /api/health reports the DB state
            log.warning("database not reachable at startup: %s", exc)
        yield
        engine.dispose()

    app = FastAPI(
        title="Overhead API",
        version="1.0.0",
        description="Live satellite catalog, pass predictions, catalog statistics and an object classifier. "
        "Data: CelesTrak.",
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.store = DataStore(engine, settings.cache_ttl_s)

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
        expose_headers=["ETag"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=2048)

    for module in (health, catalog, passes, stats, ml):
        app.include_router(module.router)

    @app.get("/", include_in_schema=False)
    def root():
        return {"name": "Overhead API", "docs": "/docs", "health": "/api/health"}

    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
