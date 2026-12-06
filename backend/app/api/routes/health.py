"""Health, system status, and dashboard endpoints."""

from __future__ import annotations

from pathlib import Path
import psutil
from fastapi import APIRouter

from app.core.config import get_settings
from app.database import pipeline_repo as prepo
from app.database import repositories as repo
from app.database.db import get_db_connection
from app.schemas.common import (
    ComponentStatus,
    DashboardStatsResponse,
    HealthResponse,
    SystemStatusResponse,
)
from app.services.embeddings.embedder import get_embedding_service
from app.services.embeddings.vector_store import get_vector_store
from app.services.generation.ollama_client import get_ollama_service

router = APIRouter(prefix="/api", tags=["system"])


def _compute_dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", app_name=settings.app_name)


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status() -> SystemStatusResponse:
    settings = get_settings()

    # Database check
    db_ok = True
    db_msg = "SQLite database is ready."
    try:
        with get_db_connection() as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception as exc:
        db_ok = False
        db_msg = f"Database error: {exc}"

    # Storage check
    storage_ok = settings.uploads_dir.exists() and settings.indexes_dir.exists()
    storage_msg = (
        "Local storage directories are writable."
        if storage_ok
        else "Local storage directories are missing."
    )

    # Embedding model check
    emb_status = get_embedding_service().status()
    emb_available = emb_status["loaded"] or emb_status["cached"]
    emb_msg = (
        f"Embedding model '{emb_status['model_name']}' is loaded."
        if emb_status["loaded"]
        else (
            f"Embedding model '{emb_status['model_name']}' is cached locally (loads on demand)."
            if emb_status["cached"]
            else f"Embedding model '{emb_status['model_name']}' is not yet downloaded; it will download to models/ on first indexing or query."
        )
    )

    # Vector index check
    vec_stats = get_vector_store().stats()
    idx_ok = True
    idx_msg = f"Vector index ready ({vec_stats['vector_count']} vectors)."

    # Ollama & Qwen check
    ollama_info = get_ollama_service().check_status()

    # Real hardware & job metrics via psutil
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path(settings.data_dir)))
    cpu_pct = psutil.cpu_percent(interval=None)
    active_jobs = prepo.list_jobs(active_only=True, limit=50)
    queued_count = sum(1 for j in active_jobs if j["overall_status"] in {"Pending", "Queued"})
    running_qa = any(j["job_type"] == "qa" and j["current_stage"] == "LLM Generation" for j in active_jobs)

    return SystemStatusResponse(
        backend=ComponentStatus(
            available=True,
            message="FastAPI backend is running.",
            details={
                "cpu_percent": cpu_pct,
                "ram_used_mb": round(vm.used / (1024 * 1024), 1),
                "ram_total_mb": round(vm.total / (1024 * 1024), 1),
                "ram_percent": vm.percent,
                "disk_free_gb": round(disk.free / (1024 * 1024 * 1024), 2),
                "disk_total_gb": round(disk.total / (1024 * 1024 * 1024), 2),
                "active_jobs": len(active_jobs),
                "queued_jobs": queued_count,
            },
        ),
        ollama=ComponentStatus(
            available=ollama_info["ollama_available"],
            message=(
                "Ollama daemon is reachable."
                if ollama_info["ollama_available"]
                else "Ollama is not running. Start Ollama to enable document question answering."
            ),
            details={"base_url": settings.ollama_base_url},
        ),
        llm_model=ComponentStatus(
            available=ollama_info["model_available"],
            message=ollama_info["message"],
            details={
                "model": settings.llm_model,
                "installed_models": ollama_info["installed_models"],
                "generating": running_qa,
            },
        ),
        embedding_model=ComponentStatus(
            available=emb_available,
            message=emb_msg,
            details=emb_status,
        ),
        database=ComponentStatus(
            available=db_ok,
            message=db_msg,
        ),
        index=ComponentStatus(
            available=idx_ok,
            message=idx_msg,
            details=vec_stats,
        ),
        storage=ComponentStatus(
            available=storage_ok,
            message=storage_msg,
            details={"storage_bytes": _compute_dir_size_bytes(Path(settings.data_dir))},
        ),
    )


@router.get("/dashboard", response_model=DashboardStatsResponse)
def dashboard_stats() -> DashboardStatsResponse:
    settings = get_settings()
    stats = repo.get_dashboard_stats()
    recent_docs = repo.list_documents()[:5]
    recent_queries = repo.list_chat_history(limit=5)
    storage_bytes = _compute_dir_size_bytes(Path(settings.data_dir))

    return DashboardStatsResponse(
        **stats,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        storage_bytes=storage_bytes,
        recent_documents=recent_docs,
        recent_queries=recent_queries,
    )
