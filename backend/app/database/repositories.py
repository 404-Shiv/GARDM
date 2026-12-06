"""SQLite repository functions for GARDM."""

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
# Documents
# ---------------------------------------------------------------------------

def create_document(
    *,
    document_id: str,
    filename: str,
    original_filename: str,
    file_hash: str,
    file_size: int,
    processing_status: str = "Uploaded",
    title: str | None = None,
    metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                document_id, filename, original_filename, file_hash, file_size,
                upload_timestamp, processing_status, title, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document_id,
                filename,
                original_filename,
                file_hash,
                file_size,
                now,
                processing_status,
                title,
                json.dumps(metadata or {}),
            ),
        )
    return get_document(document_id, db_path=db_path)  # type: ignore[return-value]


def get_document(document_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE document_id = ?", (document_id,)
        ).fetchone()
    return _row_to_document(row) if row else None


def get_document_by_hash(file_hash: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE file_hash = ?", (file_hash,)
        ).fetchone()
    return _row_to_document(row) if row else None


def list_documents(
    status: str | None = None,
    search: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM documents WHERE 1=1"
    params: list[Any] = []
    if status:
        query += " AND processing_status = ?"
        params.append(status)
    if search:
        query += " AND (LOWER(original_filename) LIKE ? OR LOWER(COALESCE(title, '')) LIKE ?)"
        like = f"%{search.lower()}%"
        params.extend([like, like])
    query += " ORDER BY upload_timestamp DESC"
    with get_db_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_document(r) for r in rows]


def update_document_status(
    document_id: str,
    status: str,
    *,
    error_message: str | None = None,
    page_count: int | None = None,
    chunk_count: int | None = None,
    indexing_timestamp: str | None = None,
    title: str | None = None,
    metadata: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    fields = ["processing_status = ?", "error_message = ?"]
    params: list[Any] = [status, error_message]
    if page_count is not None:
        fields.append("page_count = ?")
        params.append(page_count)
    if chunk_count is not None:
        fields.append("chunk_count = ?")
        params.append(chunk_count)
    if indexing_timestamp is not None:
        fields.append("indexing_timestamp = ?")
        params.append(indexing_timestamp)
    if title is not None:
        fields.append("title = ?")
        params.append(title)
    if metadata is not None:
        fields.append("metadata_json = ?")
        params.append(json.dumps(metadata))

    params.append(document_id)
    with get_db_connection(db_path) as conn:
        conn.execute(
            f"UPDATE documents SET {', '.join(fields)} WHERE document_id = ?",
            params,
        )
    return get_document(document_id, db_path=db_path)


def delete_document(document_id: str, db_path: Path | None = None) -> bool:
    with get_db_connection(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM documents WHERE document_id = ?", (document_id,)
        )
        return cur.rowcount > 0


def _row_to_document(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
    return d


# ---------------------------------------------------------------------------
# Chunks
# ---------------------------------------------------------------------------

def replace_document_chunks(
    document_id: str,
    chunks: list[dict[str, Any]],
    db_path: Path | None = None,
) -> None:
    with get_db_connection(db_path) as conn:
        conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        conn.executemany(
            """
            INSERT INTO chunks (
                chunk_id, document_id, document_name, page_number,
                chunk_index, content, token_count, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    c["chunk_id"],
                    c["document_id"],
                    c["document_name"],
                    int(c["page_number"]),
                    int(c["chunk_index"]),
                    c["content"],
                    int(c.get("token_count", 0)),
                    json.dumps(c.get("metadata", {})),
                )
                for c in chunks
            ],
        )


def list_chunks(
    document_ids: list[str] | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM chunks"
    params: list[Any] = []
    if document_ids:
        placeholders = ",".join("?" for _ in document_ids)
        query += f" WHERE document_id IN ({placeholders})"
        params.extend(document_ids)
    query += " ORDER BY document_id, page_number, chunk_index"
    with get_db_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["metadata"] = json.loads(item.pop("metadata_json", "{}") or "{}")
        result.append(item)
    return result


def get_chunks_by_ids(chunk_ids: list[str], db_path: Path | None = None) -> dict[str, dict[str, Any]]:
    if not chunk_ids:
        return {}
    placeholders = ",".join("?" for _ in chunk_ids)
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM chunks WHERE chunk_id IN ({placeholders})", chunk_ids
        ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        item = dict(r)
        item["metadata"] = json.loads(item.pop("metadata_json", "{}") or "{}")
        out[item["chunk_id"]] = item
    return out


# ---------------------------------------------------------------------------
# Queries, Answers, Citations
# ---------------------------------------------------------------------------

def save_chat_turn(
    *,
    question: str,
    selected_document_ids: list[str],
    answer_text: str,
    model_name: str,
    grounded: bool,
    confidence_score: float,
    citations: list[dict[str, Any]],
    db_path: Path | None = None,
) -> dict[str, Any]:
    query_id = f"qry_{uuid.uuid4().hex[:12]}"
    answer_id = f"ans_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()

    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO queries (query_id, question, timestamp, selected_document_ids_json)
            VALUES (?, ?, ?, ?)
            """,
            (query_id, question, now, json.dumps(selected_document_ids)),
        )
        conn.execute(
            """
            INSERT INTO answers (
                answer_id, query_id, answer_text, model_name,
                grounded, confidence_score, generation_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (answer_id, query_id, answer_text, model_name, int(grounded), confidence_score, now),
        )
        for cit in citations:
            conn.execute(
                """
                INSERT INTO citations (
                    citation_id, answer_id, document_id, document_name,
                    chunk_id, page_number, excerpt, score, verified
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cit.get("citation_id") or f"cit_{uuid.uuid4().hex[:12]}",
                    answer_id,
                    cit["document_id"],
                    cit["document_name"],
                    cit["chunk_id"],
                    int(cit["page_number"]),
                    cit["excerpt"],
                    float(cit.get("score", 0.0)),
                    int(cit.get("verified", True)),
                ),
            )
    return {
        "query_id": query_id,
        "answer_id": answer_id,
        "timestamp": now,
    }


def list_chat_history(limit: int = 50, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                q.query_id, q.question, q.timestamp, q.selected_document_ids_json,
                a.answer_id, a.answer_text, a.model_name, a.grounded,
                a.confidence_score, a.generation_timestamp
            FROM queries q
            JOIN answers a ON a.query_id = q.query_id
            ORDER BY q.timestamp DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        history: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["selected_document_ids"] = json.loads(
                item.pop("selected_document_ids_json", "[]") or "[]"
            )
            item["grounded"] = bool(item["grounded"])
            cit_rows = conn.execute(
                "SELECT * FROM citations WHERE answer_id = ? ORDER BY score DESC",
                (item["answer_id"],),
            ).fetchall()
            item["citations"] = [
                {**dict(c), "verified": bool(c["verified"])} for c in cit_rows
            ]
            history.append(item)
    return history


def clear_chat_history(db_path: Path | None = None) -> None:
    with get_db_connection(db_path) as conn:
        conn.execute("DELETE FROM queries")


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

def save_evaluation_run(run_data: dict[str, Any], db_path: Path | None = None) -> None:
    now = run_data.get("timestamp") or utc_now_iso()
    run_id = run_data["run_id"]
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO evaluation_runs (
                run_id, test_dataset, total_questions, correct_answers,
                incorrect_answers, retrieval_failures, citation_failures,
                overall_score, metrics_json, details_json, config_json, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                run_data["test_dataset"],
                int(run_data["total_questions"]),
                int(run_data["correct_answers"]),
                int(run_data["incorrect_answers"]),
                int(run_data["retrieval_failures"]),
                int(run_data["citation_failures"]),
                float(run_data["overall_score"]),
                json.dumps(run_data["metrics"]),
                json.dumps(run_data["details"]),
                json.dumps(run_data["config"]),
                now,
            ),
        )
        for metric_name, metric_value in run_data["metrics"].items():
            conn.execute(
                """
                INSERT INTO evaluations (
                    evaluation_id, run_id, test_dataset, metric_name, metric_value, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    f"ev_{uuid.uuid4().hex[:12]}",
                    run_id,
                    run_data["test_dataset"],
                    metric_name,
                    float(metric_value),
                    now,
                ),
            )


def get_latest_evaluation_run(db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM evaluation_runs ORDER BY timestamp DESC LIMIT 1"
        ).fetchone()
    return _row_to_eval_run(row) if row else None


def list_evaluation_runs(limit: int = 20, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM evaluation_runs ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_eval_run(r) for r in rows]


def _row_to_eval_run(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["metrics"] = json.loads(d.pop("metrics_json", "{}") or "{}")
    d["details"] = json.loads(d.pop("details_json", "[]") or "[]")
    d["config"] = json.loads(d.pop("config_json", "{}") or "{}")
    return d


# ---------------------------------------------------------------------------
# Settings Persistence & Dashboard Stats
# ---------------------------------------------------------------------------

def save_persisted_settings(settings_dict: dict[str, Any], db_path: Path | None = None) -> None:
    now = utc_now_iso()
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value_json, updated_at)
            VALUES ('runtime_settings', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
            """,
            (json.dumps(settings_dict), now),
        )


def load_persisted_settings(db_path: Path | None = None) -> dict[str, Any] | None:
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT value_json FROM app_settings WHERE key = 'runtime_settings'"
        ).fetchone()
    if not row:
        return None
    return json.loads(row["value_json"])


def get_dashboard_stats(db_path: Path | None = None) -> dict[str, Any]:
    with get_db_connection(db_path) as conn:
        doc_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_documents,
                SUM(CASE WHEN processing_status = 'Indexed' THEN 1 ELSE 0 END) AS indexed_documents,
                SUM(CASE WHEN processing_status = 'Failed' THEN 1 ELSE 0 END) AS failed_documents,
                COALESCE(SUM(page_count), 0) AS total_pages,
                COALESCE(SUM(chunk_count), 0) AS total_chunks
            FROM documents
            """
        ).fetchone()
        qry_row = conn.execute("SELECT COUNT(*) AS total_queries FROM queries").fetchone()

    return {
        "total_documents": int(doc_row["total_documents"] or 0),
        "indexed_documents": int(doc_row["indexed_documents"] or 0),
        "failed_documents": int(doc_row["failed_documents"] or 0),
        "total_pages": int(doc_row["total_pages"] or 0),
        "total_chunks": int(doc_row["total_chunks"] or 0),
        "total_queries": int(qry_row["total_queries"] or 0),
    }
