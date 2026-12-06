"""Pipeline monitoring, SSE streaming, verification, cancellation, and retry routes."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.database import pipeline_repo as prepo
from app.schemas.pipeline import (
    JobActionResponse,
    PipelineEventResponse,
    PipelineJobResponse,
    PipelineStageResponse,
    VerificationResultResponse,
    VerificationSummaryResponse,
)
from app.services.ingestion.pipeline import process_document
from app.services.pipeline.event_bus import get_event_bus

router = APIRouter(tags=["pipeline"])


@router.get("/api/pipeline/jobs", response_model=list[PipelineJobResponse])
def get_pipeline_jobs(
    job_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[PipelineJobResponse]:
    jobs = prepo.list_jobs(job_type=job_type, status=status, limit=limit)
    return [PipelineJobResponse(**j) for j in jobs]


@router.get("/api/pipeline/active", response_model=list[PipelineJobResponse])
def get_active_jobs() -> list[PipelineJobResponse]:
    jobs = prepo.list_jobs(active_only=True, limit=50)
    return [PipelineJobResponse(**j) for j in jobs]


@router.get("/api/pipeline/history", response_model=list[PipelineJobResponse])
def get_pipeline_history(
    job_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[PipelineJobResponse]:
    jobs = prepo.list_jobs(job_type=job_type, status=status, limit=limit)
    return [PipelineJobResponse(**j) for j in jobs]


@router.get("/api/pipeline/jobs/{job_id}", response_model=PipelineJobResponse)
def get_pipeline_job(job_id: str) -> PipelineJobResponse:
    job = prepo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")
    return PipelineJobResponse(**job)


@router.get("/api/pipeline/stages/{job_id}", response_model=list[PipelineStageResponse])
def get_pipeline_stages(job_id: str) -> list[PipelineStageResponse]:
    job = prepo.get_job(job_id, include_stages=False)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")
    return [PipelineStageResponse(**s) for s in prepo.list_stages(job_id)]


@router.get("/api/pipeline/jobs/{job_id}/events", response_model=list[PipelineEventResponse])
def get_pipeline_events(
    job_id: str,
    after_seq_id: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[PipelineEventResponse]:
    job = prepo.get_job(job_id, include_stages=False)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")
    events = prepo.list_events(job_id, after_seq_id=after_seq_id, limit=limit)
    return [PipelineEventResponse(**e) for e in events]


@router.get("/api/pipeline/jobs/{job_id}/stream")
def stream_pipeline_job(
    job_id: str,
    last_event_id_query: int = Query(default=0, alias="last_event_id", ge=0),
    last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    job = prepo.get_job(job_id, include_stages=False)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")

    last_seq = last_event_id_query
    if last_event_id_header and last_event_id_header.isdigit():
        last_seq = max(last_seq, int(last_event_id_header))

    bus = get_event_bus()
    return StreamingResponse(
        bus.stream_job_sse(job_id, last_event_id=last_seq),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.get("/api/pipeline/verification/{job_id}", response_model=list[VerificationResultResponse])
def get_job_verification(job_id: str) -> list[VerificationResultResponse]:
    job = prepo.get_job(job_id, include_stages=False)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")
    rows = prepo.list_verifications(job_id=job_id)
    return [VerificationResultResponse(**r) for r in rows]


@router.post("/api/pipeline/jobs/{job_id}/cancel", response_model=JobActionResponse)
def cancel_pipeline_job(job_id: str) -> JobActionResponse:
    job = prepo.get_job(job_id, include_stages=False)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")
    if job["overall_status"] in {"Completed", "Verified", "Failed", "Cancelled"}:
        return JobActionResponse(
            job_id=job_id,
            status=job["overall_status"],
            message=f"Job is already in terminal state '{job['overall_status']}'.",
        )
    prepo.request_job_cancel(job_id)
    get_event_bus().publish(
        job_id=job_id,
        stage_id=None,
        event_type="cancel_requested",
        event_message="Cooperative cancellation requested by user.",
    )
    return JobActionResponse(
        job_id=job_id,
        status="Cancelling",
        message="Cooperative cancellation requested; job will stop safely at the next checkpoint.",
    )


@router.post("/api/pipeline/jobs/{job_id}/retry", response_model=JobActionResponse)
def retry_pipeline_job(job_id: str) -> JobActionResponse:
    job = prepo.get_job(job_id, include_stages=False)
    if job is None:
        raise HTTPException(status_code=404, detail="Pipeline job not found.")
    if job["overall_status"] not in {"Failed", "Cancelled"}:
        raise HTTPException(
            status_code=409,
            detail=f"Only Failed or Cancelled jobs can be retried (current status: {job['overall_status']}).",
        )
    if job["retry_count"] >= job["max_retries"]:
        raise HTTPException(
            status_code=409,
            detail=f"Maximum retry limit ({job['max_retries']}) reached for this job.",
        )

    if job["job_type"] != "ingestion" or not job.get("document_id"):
        raise HTTPException(
            status_code=400,
            detail="Only document ingestion jobs can be retried directly from this endpoint.",
        )

    new_retry = job["retry_count"] + 1
    prepo.update_job(job_id, overall_status="Retrying", retry_count=new_retry, cancel_requested=False)
    get_event_bus().publish(
        job_id=job_id,
        stage_id=None,
        event_type="job_retrying",
        event_message=f"Retrying ingestion job (attempt {new_retry}/{job['max_retries']}).",
    )
    updated_doc = process_document(job["document_id"], existing_job_id=job_id)
    final_job = prepo.get_job(job_id, include_stages=False)
    return JobActionResponse(
        job_id=job_id,
        status=final_job["overall_status"] if final_job else updated_doc["processing_status"],
        message=f"Retry attempt {new_retry} finished.",
    )


@router.get("/api/verification/summary", response_model=VerificationSummaryResponse)
def verification_summary() -> VerificationSummaryResponse:
    summary = prepo.get_verification_summary()
    return VerificationSummaryResponse(**summary)
