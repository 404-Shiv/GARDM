"""Pydantic schemas for Live Pipeline Transparency, Verification, and Recovery."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class PipelineStageResponse(BaseModel):
    stage_id: str
    job_id: str
    stage_name: str
    stage_order: int
    stage_status: str
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: float | None = None
    input_count: int = 0
    output_count: int = 0
    verification_status: str = "Pending"
    error_message: str | None = None
    stage_metadata: dict[str, Any] = {}


class PipelineEventResponse(BaseModel):
    seq_id: int
    event_id: str
    job_id: str
    stage_id: str | None = None
    event_type: str
    event_message: str
    timestamp: str
    metadata: dict[str, Any] = {}


class VerificationResultResponse(BaseModel):
    verification_id: str
    job_id: str
    stage_id: str | None = None
    category: str
    check_name: str
    description: str
    actual_result: str
    expected_result: str
    status: str
    failure_explanation: str | None = None
    timestamp: str


class PipelineJobResponse(BaseModel):
    job_id: str
    job_type: str
    document_id: str | None = None
    query_id: str | None = None
    title: str
    overall_status: str
    current_stage: str | None = None
    progress_current: int = 0
    progress_total: int = 0
    progress_percent: float | None = None
    cancel_requested: bool = False
    retry_count: int = 0
    max_retries: int = 2
    error_category: str | None = None
    error_message: str | None = None
    created_at: str
    started_at: str | None = None
    updated_at: str
    completed_at: str | None = None
    metadata: dict[str, Any] = {}
    stages: list[PipelineStageResponse] = []


class VerificationSummaryResponse(BaseModel):
    total_checks: int
    passed: int
    failed: int
    warnings: int
    pending: int
    by_category: dict[str, dict[str, int]]
    recent_checks: list[VerificationResultResponse]


class JobActionResponse(BaseModel):
    job_id: str
    status: str
    message: str
