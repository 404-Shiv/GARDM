"""Common health, system status, and dashboard schemas."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str = "1.0.0"


class ComponentStatus(BaseModel):
    available: bool
    message: str
    details: dict[str, Any] = {}


class SystemStatusResponse(BaseModel):
    backend: ComponentStatus
    ollama: ComponentStatus
    llm_model: ComponentStatus
    embedding_model: ComponentStatus
    database: ComponentStatus
    index: ComponentStatus
    storage: ComponentStatus


class DashboardStatsResponse(BaseModel):
    total_documents: int
    indexed_documents: int
    failed_documents: int
    total_pages: int
    total_chunks: int
    total_queries: int
    llm_model: str
    embedding_model: str
    storage_bytes: int
    recent_documents: list[dict[str, Any]]
    recent_queries: list[dict[str, Any]]
