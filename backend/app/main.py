"""FastAPI application entry point for GARDM."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    chat,
    documents,
    evaluation,
    health,
    pipeline,
    search,
    settings as settings_route,
)
from app.core.config import Settings, get_settings, update_runtime_settings
from app.database import pipeline_repo as prepo
from app.database import repositories as repo
from app.database.db import init_db
from app.services.embeddings.vector_store import get_vector_store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    init_db(cfg.db_path)
    prepo.recover_interrupted_jobs(cfg.db_path)
    persisted = repo.load_persisted_settings(cfg.db_path)
    if persisted:
        try:
            merged = {**cfg.model_dump(), **persisted}
            update_runtime_settings(Settings(**merged))
        except Exception:
            pass
    get_vector_store().load()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="GARDM API",
        description="Local Document Intelligence and Retrieval-Augmented Generation System",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(search.router)
    app.include_router(chat.router)
    app.include_router(evaluation.router)
    app.include_router(settings_route.router)
    app.include_router(pipeline.router)

    return app


app = create_app()
