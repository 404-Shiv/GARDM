"""SQLite persistence for pipeline jobs, stages, events, and verification checks."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database.db import get_db_connection


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def create_job(
    *,
    job_id: str | None = None,
    job_type: str,
    title: str,
    document_id: str | None = None,
    query_id: str | None = None,
    overall_status: str = "Pending",
    metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    jid = job_id or f"job_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO pipeline_jobs (
                job_id, job_type, document_id, query_id, title,
                overall_status, created_at, updated_at, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                jid,
                job_type,
                document_id,
                query_id,
                title,
                overall_status,
                now,
                now,
                json.dumps(metadata or {}),
            ),
        )
    return get_job(jid, db_path=db_path)  # type: ignore[return-value]


def update_job(
    job_id: str,
    *,
    overall_status: str | None = None,
    current_stage: str | None = None,
    progress_current: int | None = None,
    progress_total: int | None = None,
    progress_percent: float | None = None,
    clear_progress_percent: bool = False,
    error_category: str | None = None,
    error_message: str | None = None,
    clear_error: bool = False,
    started_at: str | None = None,
    completed_at: str | None = None,
    retry_count: int | None = None,
    cancel_requested: bool | None = None,
    document_id: str | None = None,
    query_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    now = utc_now_iso()
    fields = ["updated_at = ?"]
    params: list[Any] = [now]

    if overall_status is not None:
        fields.append("overall_status = ?")
        params.append(overall_status)
    if current_stage is not None:
        fields.append("current_stage = ?")
        params.append(current_stage)
    if progress_current is not None:
        fields.append("progress_current = ?")
        params.append(progress_current)
    if progress_total is not None:
        fields.append("progress_total = ?")
        params.append(progress_total)
    if clear_progress_percent:
        fields.append("progress_percent = NULL")
    elif progress_percent is not None:
        fields.append("progress_percent = ?")
        params.append(progress_percent)
    if clear_error:
        fields.append("error_category = NULL")
        fields.append("error_message = NULL")
    else:
        if error_category is not None:
            fields.append("error_category = ?")
            params.append(error_category)
        if error_message is not None:
            fields.append("error_message = ?")
            params.append(error_message)
    if started_at is not None:
        fields.append("started_at = ?")
        params.append(started_at)
    if completed_at is not None:
        fields.append("completed_at = ?")
        params.append(completed_at)
    if retry_count is not None:
        fields.append("retry_count = ?")
        params.append(retry_count)
    if cancel_requested is not None:
        fields.append("cancel_requested = ?")
        params.append(int(cancel_requested))
    if document_id is not None:
        fields.append("document_id = ?")
        params.append(document_id)
    if query_id is not None:
        fields.append("query_id = ?")
        params.append(query_id)
    if metadata is not None:
        fields.append("metadata_json = ?")
        params.append(json.dumps(metadata))

    params.append(job_id)
    with get_db_connection(db_path) as conn:
        conn.execute(
            f"UPDATE pipeline_jobs SET {', '.join(fields)} WHERE job_id = ?",
            params,
        )
    return get_job(job_id, db_path=db_path)


def request_job_cancel(job_id: str, db_path: Path | None = None) -> bool:
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE pipeline_jobs SET cancel_requested = 1, updated_at = ? WHERE job_id = ?",
            (now, job_id),
        )
        return cur.rowcount > 0


def is_job_cancel_requested(job_id: str, db_path: Path | None = None) -> bool:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT cancel_requested FROM pipeline_jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
    return bool(row and row["cancel_requested"])


def get_job(job_id: str, include_stages: bool = True, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM pipeline_jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        if not row:
            return None
        job = _row_to_job(row)
        if include_stages:
            stage_rows = conn.execute(
                "SELECT * FROM pipeline_stages WHERE job_id = ? ORDER BY stage_order ASC",
                (job_id,),
            ).fetchall()
            job["stages"] = [_row_to_stage(s) for s in stage_rows]
        else:
            job["stages"] = []
        return job


def list_jobs(
    *,
    job_type: str | None = None,
    status: str | None = None,
    active_only: bool = False,
    limit: int = 50,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM pipeline_jobs WHERE 1=1"
    params: list[Any] = []
    if job_type:
        query += " AND job_type = ?"
        params.append(job_type)
    if status:
        query += " AND overall_status = ?"
        params.append(status)
    if active_only:
        query += " AND overall_status IN ('Pending', 'Queued', 'Running', 'Verifying', 'Retrying')"
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with get_db_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        jobs = []
        for r in rows:
            job = _row_to_job(r)
            s_rows = conn.execute(
                "SELECT * FROM pipeline_stages WHERE job_id = ? ORDER BY stage_order ASC",
                (job["job_id"],),
            ).fetchall()
            job["stages"] = [_row_to_stage(s) for s in s_rows]
            jobs.append(job)
    return jobs


def recover_interrupted_jobs(db_path: Path | None = None) -> int:
    """Mark jobs left in Running/Queued/Verifying after a backend restart as Failed."""
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT job_id FROM pipeline_jobs WHERE overall_status IN ('Running', 'Queued', 'Verifying', 'Retrying')"
        ).fetchall()
        if not rows:
            return 0
        for r in rows:
            jid = r["job_id"]
            conn.execute(
                """
                UPDATE pipeline_jobs
                SET overall_status = 'Failed',
                    error_category = 'process_interrupted',
                    error_message = 'Job was interrupted by backend restart and can be safely retried.',
                    completed_at = ?,
                    updated_at = ?
                WHERE job_id = ?
                """,
                (now, now, jid),
            )
            conn.execute(
                """
                UPDATE pipeline_stages
                SET stage_status = 'Failed',
                    error_message = 'Interrupted by backend restart.',
                    completed_at = ?
                WHERE job_id = ? AND stage_status IN ('Running', 'Verifying')
                """,
                (now, jid),
            )
        return len(rows)


def _row_to_job(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["cancel_requested"] = bool(d.get("cancel_requested", 0))
    d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
    return d


# ---------------------------------------------------------------------------
# Stages
# ---------------------------------------------------------------------------

def init_job_stages(
    job_id: str,
    stage_names: list[str],
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    with get_db_connection(db_path) as conn:
        conn.execute("DELETE FROM pipeline_stages WHERE job_id = ?", (job_id,))
        for idx, name in enumerate(stage_names, start=1):
            sid = f"{job_id}_s{idx:02d}"
            conn.execute(
                """
                INSERT INTO pipeline_stages (
                    stage_id, job_id, stage_name, stage_order, stage_status, verification_status
                ) VALUES (?, ?, ?, ?, 'Pending', 'Pending')
                """,
                (sid, job_id, name, idx),
            )
    return list_stages(job_id, db_path=db_path)


def update_stage(
    stage_id: str,
    *,
    stage_status: str | None = None,
    started_at: str | None = None,
    completed_at: str | None = None,
    duration_ms: float | None = None,
    input_count: int | None = None,
    output_count: int | None = None,
    verification_status: str | None = None,
    error_message: str | None = None,
    clear_error: bool = False,
    stage_metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    fields: list[str] = []
    params: list[Any] = []
    if stage_status is not None:
        fields.append("stage_status = ?")
        params.append(stage_status)
    if started_at is not None:
        fields.append("started_at = ?")
        params.append(started_at)
    if completed_at is not None:
        fields.append("completed_at = ?")
        params.append(completed_at)
    if duration_ms is not None:
        fields.append("duration_ms = ?")
        params.append(duration_ms)
    if input_count is not None:
        fields.append("input_count = ?")
        params.append(input_count)
    if output_count is not None:
        fields.append("output_count = ?")
        params.append(output_count)
    if verification_status is not None:
        fields.append("verification_status = ?")
        params.append(verification_status)
    if clear_error:
        fields.append("error_message = NULL")
    elif error_message is not None:
        fields.append("error_message = ?")
        params.append(error_message)
    if stage_metadata is not None:
        fields.append("stage_metadata_json = ?")
        params.append(json.dumps(stage_metadata))

    if not fields:
        return get_stage(stage_id, db_path=db_path)

    params.append(stage_id)
    with get_db_connection(db_path) as conn:
        conn.execute(
            f"UPDATE pipeline_stages SET {', '.join(fields)} WHERE stage_id = ?",
            params,
        )
    return get_stage(stage_id, db_path=db_path)


def get_stage(stage_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM pipeline_stages WHERE stage_id = ?", (stage_id,)
        ).fetchone()
    return _row_to_stage(row) if row else None


def list_stages(job_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM pipeline_stages WHERE job_id = ? ORDER BY stage_order ASC",
            (job_id,),
        ).fetchall()
    return [_row_to_stage(r) for r in rows]


def _row_to_stage(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["stage_metadata"] = json.loads(d.pop("stage_metadata_json", "{}") or "{}")
    return d


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def append_event(
    *,
    job_id: str,
    stage_id: str | None,
    event_type: str,
    event_message: str,
    metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    event_id = f"evt_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO pipeline_events (
                event_id, job_id, stage_id, event_type, event_message, timestamp, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                job_id,
                stage_id,
                event_type,
                event_message,
                now,
                json.dumps(metadata or {}),
            ),
        )
        seq_id = cur.lastrowid
    return {
        "seq_id": int(seq_id),
        "event_id": event_id,
        "job_id": job_id,
        "stage_id": stage_id,
        "event_type": event_type,
        "event_message": event_message,
        "timestamp": now,
        "metadata": metadata or {},
    }


def list_events(
    job_id: str,
    *,
    after_seq_id: int = 0,
    limit: int = 200,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM pipeline_events
            WHERE job_id = ? AND seq_id > ?
            ORDER BY seq_id ASC
            LIMIT ?
            """,
            (job_id, after_seq_id, limit),
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def _row_to_event(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
    return d


# ---------------------------------------------------------------------------
# Verification Results
# ---------------------------------------------------------------------------

def record_verification(
    *,
    job_id: str,
    stage_id: str | None,
    category: str,
    check_name: str,
    description: str,
    actual_result: str,
    expected_result: str,
    status: str,
    failure_explanation: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    vid = f"ver_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO verification_results (
                verification_id, job_id, stage_id, category, check_name,
                description, actual_result, expected_result, status,
                failure_explanation, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vid,
                job_id,
                stage_id,
                category,
                check_name,
                description,
                actual_result,
                expected_result,
                status,
                failure_explanation,
                now,
            ),
        )
    return {
        "verification_id": vid,
        "job_id": job_id,
        "stage_id": stage_id,
        "category": category,
        "check_name": check_name,
        "description": description,
        "actual_result": actual_result,
        "expected_result": expected_result,
        "status": status,
        "failure_explanation": failure_explanation,
        "timestamp": now,
    }


def list_verifications(
    *,
    job_id: str | None = None,
    status: str | None = None,
    category: str | None = None,
    limit: int = 200,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM verification_results WHERE 1=1"
    params: list[Any] = []
    if job_id:
        query += " AND job_id = ?"
        params.append(job_id)
    if status:
        query += " AND status = ?"
        params.append(status)
    if category:
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY timestamp DESC LIMIT ?"
    params.append(limit)

    with get_db_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_verification_summary(db_path: Path | None = None) -> dict[str, Any]:
    with get_db_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM verification_results ORDER BY timestamp DESC").fetchall()

    total = len(rows)
    passed = sum(1 for r in rows if r["status"] == "passed")
    failed = sum(1 for r in rows if r["status"] == "failed")
    warnings = sum(1 for r in rows if r["status"] == "warning")
    pending = sum(1 for r in rows if r["status"] == "pending")

    by_category: dict[str, dict[str, int]] = {}
    for r in rows:
        cat = r["category"]
        if cat not in by_category:
            by_category[cat] = {"passed": 0, "failed": 0, "warning": 0, "pending": 0}
        st = r["status"] if r["status"] in by_category[cat] else "pending"
        by_category[cat][st] += 1

    return {
        "total_checks": total,
        "passed": passed,
        "failed": failed,
        "warnings": warnings,
        "pending": pending,
        "by_category": by_category,
        "recent_checks": [dict(r) for r in rows[:50]],
    }
