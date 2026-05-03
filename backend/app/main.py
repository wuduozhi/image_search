"""FastAPI application entry."""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.routers import admin, images, search

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    yield
    try:
        from app import deps

        if deps._embedder is not None:
            await deps._embedder.aclose()
            deps._embedder = None
    except Exception as e:  # noqa: BLE001
        logger.warning("embedder shutdown: %s", e)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Multimodal Image Search API", lifespan=lifespan)

    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    storage = Path(settings.storage_dir)
    storage.mkdir(parents=True, exist_ok=True)
    app.mount(settings.static_url_prefix, StaticFiles(directory=str(storage)), name="static")

    app.include_router(images.router)
    app.include_router(search.router)
    app.include_router(admin.router)

    @app.get("/api/health")
    async def health():
        from app.response import ok

        return ok({"status": "ok"})

    return app


app = create_app()
