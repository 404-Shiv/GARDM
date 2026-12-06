"""Pipeline job lifecycle manager with weighted progress and cooperative cancellation."""

from __future__ import annotations

import time
from typing import Any

from app.database import pipeline_repo as prepo
from app.services.pipeline.event_bus import get_event_bus


class PipelineCancelledError(RuntimeError):
    """Raised when a running job observes a cooperative cancellation request."""


INGESTION_STAGES = [
    "Document Upload",
    "PDF Validation",
    "Text Extraction",
    "Document Preprocessing",
    "Structure-Aware Chunking",
    "Embedding Generation",
    "Vector Indexing",
    "BM25 Indexing",
    "Index Consistency Check",
    "Final Document Readiness",
]

INGESTION_STAGE_WEIGHTS = {
    "Document Upload": 0.05,
    "PDF Validation": 0.05,
    "Text Extraction": 0.20,
    "Document Preprocessing": 0.05,
    "Structure-Aware Chunking": 0.10,
    "Embedding Generation": 0.30,
    "Vector Indexing": 0.10,
    "BM25 Indexing": 0.05,
    "Index Consistency Check": 0.05,
    "Final Document Readiness": 0.05,
}

QA_STAGES = [
    "Query Received",
    "Query Preprocessing",
    "Query Classification",
    "Query Expansion",
    "Semantic Retrieval",
    "BM25 Retrieval",
    "RRF Fusion",
    "Reranking",
    "Context Assembly",
    "LLM Generation",
    "Claim Verification",
    "Citation Verification",
    "Final Response",
]

QA_STAGE_WEIGHTS = {
    "Query Received": 0.02,
    "Query Preprocessing": 0.03,
    "Query Classification": 0.03,
    "Query Expansion": 0.04,
    "Semantic Retrieval": 0.12,
    "BM25 Retrieval": 0.08,
    "RRF Fusion": 0.05,
    "Reranking": 0.08,
    "Context Assembly": 0.05,
    "LLM Generation": 0.35,
    "Claim Verification": 0.06,
    "Citation Verification": 0.06,
    "Final Response": 0.03,
}


class JobTracker:
    """Tracks a single pipeline job execution with truthful stage timings and events."""

    def __init__(self, job_id: str, job_type: str) -> None:
        self.job_id = job_id
        self.job_type = job_type
        self.bus = get_event_bus()
        self.stages = {
            s["stage_name"]: s for s in prepo.list_stages(job_id)
        }
        self._stage_starts: dict[str, float] = {}
        self._weights = INGESTION_STAGE_WEIGHTS if job_type == "ingestion" else QA_STAGE_WEIGHTS

    def check_cancelled(self) -> None:
        if prepo.is_job_cancel_requested(self.job_id):
            raise PipelineCancelledError("Job cancelled cooperatively by user.")

    def start_job(self) -> None:
        now = prepo.utc_now_iso()
        prepo.update_job(
            self.job_id,
            overall_status="Running",
            started_at=now,
            clear_error=True,
        )
        self.bus.publish(
            job_id=self.job_id,
            stage_id=None,
            event_type="job_started",
            event_message=f"Started {self.job_type} pipeline job.",
        )

    def start_stage(
        self,
        stage_name: str,
        *,
        input_count: int = 0,
        status: str = "Running",
        message: str | None = None,
    ) -> str:
        self.check_cancelled()
        stage = self.stages[stage_name]
        sid = stage["stage_id"]
        now = prepo.utc_now_iso()
        self._stage_starts[sid] = time.perf_counter()

        prepo.update_stage(
            sid,
            stage_status=status,
            started_at=now,
            input_count=input_count,
            clear_error=True,
        )
        prepo.update_job(
            self.job_id,
            overall_status="Verifying" if status == "Verifying" else "Running",
            current_stage=stage_name,
        )
        self.bus.publish(
            job_id=self.job_id,
            stage_id=sid,
            event_type="stage_started",
            event_message=message or f"Started stage: {stage_name}",
            metadata={"stage_name": stage_name, "input_count": input_count},
        )
        return sid

    def update_stage_progress(
        self,
        stage_name: str,
        *,
        completed: int,
        total: int,
        message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.check_cancelled()
        stage = self.stages[stage_name]
        sid = stage["stage_id"]
        prepo.update_stage(
            sid,
            output_count=completed,
            stage_metadata={**(metadata or {}), "completed": completed, "total": total},
        )
        # Recompute weighted progress including sub-stage fraction
        stage_frac = (completed / total) if total > 0 else 0.0
        pct = self._compute_weighted_progress(active_stage=stage_name, active_frac=stage_frac)
        prepo.update_job(
            self.job_id,
            progress_current=completed,
            progress_total=total,
            progress_percent=pct,
        )
        self.bus.publish(
            job_id=self.job_id,
            stage_id=sid,
            event_type="stage_progress",
            event_message=message or f"{stage_name}: {completed}/{total}",
            metadata={"stage_name": stage_name, "completed": completed, "total": total},
        )

    def complete_stage(
        self,
        stage_name: str,
        *,
        output_count: int = 0,
        verification_status: str = "Verified",
        status: str = "Completed",
        metadata: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> None:
        stage = self.stages[stage_name]
        sid = stage["stage_id"]
        now = prepo.utc_now_iso()
        elapsed_ms = (
            round((time.perf_counter() - self._stage_starts[sid]) * 1000.0, 2)
            if sid in self._stage_starts
            else 0.0
        )
        prepo.update_stage(
            sid,
            stage_status=status,
            completed_at=now,
            duration_ms=elapsed_ms,
            output_count=output_count,
            verification_status=verification_status,
            stage_metadata=metadata or {},
        )
        self.stages[stage_name]["stage_status"] = status
        pct = self._compute_weighted_progress()
        prepo.update_job(self.job_id, progress_percent=pct)

        self.bus.publish(
            job_id=self.job_id,
            stage_id=sid,
            event_type="stage_completed",
            event_message=message or f"Completed {stage_name} ({elapsed_ms:.0f} ms)",
            metadata={
                "stage_name": stage_name,
                "duration_ms": elapsed_ms,
                "output_count": output_count,
                "verification_status": verification_status,
            },
        )

    def fail_stage(
        self,
        stage_name: str,
        *,
        error_category: str,
        error_message: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        stage = self.stages[stage_name]
        sid = stage["stage_id"]
        now = prepo.utc_now_iso()
        elapsed_ms = (
            round((time.perf_counter() - self._stage_starts[sid]) * 1000.0, 2)
            if sid in self._stage_starts
            else 0.0
        )
        prepo.update_stage(
            sid,
            stage_status="Failed",
            completed_at=now,
            duration_ms=elapsed_ms,
            verification_status="Failed",
            error_message=error_message,
            stage_metadata=metadata or {},
        )
        prepo.update_job(
            self.job_id,
            overall_status="Failed",
            current_stage=stage_name,
            error_category=error_category,
            error_message=error_message,
            completed_at=now,
        )
        self.bus.publish(
            job_id=self.job_id,
            stage_id=sid,
            event_type="job_failed",
            event_message=f"Failed at {stage_name}: {error_message}",
            metadata={"stage_name": stage_name, "error_category": error_category},
        )

    def cancel_job(self, stage_name: str | None) -> None:
        now = prepo.utc_now_iso()
        if stage_name and stage_name in self.stages:
            sid = self.stages[stage_name]["stage_id"]
            prepo.update_stage(
                sid,
                stage_status="Cancelled",
                completed_at=now,
                error_message="Cancelled by user.",
            )
        prepo.update_job(
            self.job_id,
            overall_status="Cancelled",
            completed_at=now,
            error_category="cancelled",
            error_message="Job cancelled cooperatively.",
        )
        self.bus.publish(
            job_id=self.job_id,
            stage_id=None,
            event_type="job_cancelled",
            event_message="Job cancelled cooperatively.",
        )

    def complete_job(self, *, status: str = "Verified", message: str | None = None) -> None:
        now = prepo.utc_now_iso()
        prepo.update_job(
            self.job_id,
            overall_status=status,
            progress_percent=100.0,
            completed_at=now,
        )
        self.bus.publish(
            job_id=self.job_id,
            stage_id=None,
            event_type="job_completed",
            event_message=message or f"Pipeline job finished with status: {status}",
            metadata={"overall_status": status},
        )

    def _compute_weighted_progress(
        self, active_stage: str | None = None, active_frac: float = 0.0
    ) -> float:
        total_w = sum(self._weights.values()) or 1.0
        done_w = 0.0
        for name, weight in self._weights.items():
            st = self.stages.get(name, {}).get("stage_status")
            if st in {"Completed", "Verified"}:
                done_w += weight
            elif name == active_stage and active_frac > 0.0:
                done_w += weight * min(1.0, active_frac)
        return round((done_w / total_w) * 100.0, 1)
