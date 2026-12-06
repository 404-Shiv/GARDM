"""Settings routes with validation and embedding-model change protection."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.config import Settings, get_settings, update_runtime_settings
from app.database import repositories as repo
from app.schemas.evaluation import SettingsUpdateRequest
from app.services.embeddings.vector_store import get_vector_store

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_current_settings() -> dict:
    settings = get_settings()
    return {
        **settings.model_dump(),
        "uploads_dir": str(settings.uploads_dir),
        "indexes_dir": str(settings.indexes_dir),
        "db_path": str(settings.db_path),
    }


@router.put("")
def update_settings(payload: SettingsUpdateRequest) -> dict:
    current = get_settings()
    updates = payload.model_dump(exclude_none=True, exclude={"confirm_embedding_model_change"})

    if (
        "embedding_model" in updates
        and updates["embedding_model"] != current.embedding_model
    ):
        vec_count = get_vector_store().stats()["vector_count"]
        if vec_count > 0 and not payload.confirm_embedding_model_change:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Changing the embedding model requires clearing/rebuilding the existing vector index "
                    f"({vec_count} vectors). Set confirm_embedding_model_change=true to proceed."
                ),
            )
        if vec_count > 0 and payload.confirm_embedding_model_change:
            get_vector_store().clear()

    merged = {**current.model_dump(), **updates}
    try:
        validated = Settings(**merged)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    update_runtime_settings(validated)
    repo.save_persisted_settings(validated.model_dump())

    return {
        **validated.model_dump(),
        "uploads_dir": str(validated.uploads_dir),
        "indexes_dir": str(validated.indexes_dir),
        "db_path": str(validated.db_path),
    }
