"""SQLite database initialization and connection management."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    upload_timestamp TEXT NOT NULL,
    processing_status TEXT NOT NULL,
    error_message TEXT,
    page_count INTEGER DEFAULT 0,
    chunk_count INTEGER DEFAULT 0,
    indexing_timestamp TEXT,
    title TEXT,
    metadata_json TEXT DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(file_hash);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(processing_status);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    document_name TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    metadata_json TEXT DEFAULT '{}',
    FOREIGN KEY (document_id) REFERENCES documents(document_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_page ON chunks(document_id, page_number);

CREATE TABLE IF NOT EXISTS queries (
    query_id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    selected_document_ids_json TEXT DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS answers (
    answer_id TEXT PRIMARY KEY,
    query_id TEXT NOT NULL,
    answer_text TEXT NOT NULL,
    model_name TEXT NOT NULL,
    grounded INTEGER NOT NULL DEFAULT 1,
    confidence_score REAL DEFAULT 0.0,
    generation_timestamp TEXT NOT NULL,
    FOREIGN KEY (query_id) REFERENCES queries(query_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS citations (
    citation_id TEXT PRIMARY KEY,
    answer_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    document_name TEXT NOT NULL,
    chunk_id TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    excerpt TEXT NOT NULL,
    score REAL DEFAULT 0.0,
    verified INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (answer_id) REFERENCES answers(answer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    run_id TEXT PRIMARY KEY,
    test_dataset TEXT NOT NULL,
    total_questions INTEGER NOT NULL,
    correct_answers INTEGER NOT NULL,
    incorrect_answers INTEGER NOT NULL,
    retrieval_failures INTEGER NOT NULL,
    citation_failures INTEGER NOT NULL,
    overall_score REAL NOT NULL,
    metrics_json TEXT NOT NULL,
    details_json TEXT NOT NULL,
    config_json TEXT NOT NULL,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluations (
    evaluation_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    test_dataset TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value REAL NOT NULL,
    timestamp TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES evaluation_runs(run_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_jobs (
    job_id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,
    document_id TEXT,
    query_id TEXT,
    title TEXT NOT NULL,
    overall_status TEXT NOT NULL,
    current_stage TEXT,
    progress_current INTEGER DEFAULT 0,
    progress_total INTEGER DEFAULT 0,
    progress_percent REAL,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 2,
    error_category TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    metadata_json TEXT DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_status ON pipeline_jobs(overall_status);
CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_type ON pipeline_jobs(job_type);
CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_doc ON pipeline_jobs(document_id);

CREATE TABLE IF NOT EXISTS pipeline_stages (
    stage_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    stage_name TEXT NOT NULL,
    stage_order INTEGER NOT NULL,
    stage_status TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    duration_ms REAL,
    input_count INTEGER DEFAULT 0,
    output_count INTEGER DEFAULT 0,
    verification_status TEXT DEFAULT 'Pending',
    error_message TEXT,
    stage_metadata_json TEXT DEFAULT '{}',
    FOREIGN KEY (job_id) REFERENCES pipeline_jobs(job_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_pipeline_stages_job ON pipeline_stages(job_id, stage_order);

CREATE TABLE IF NOT EXISTS pipeline_events (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    job_id TEXT NOT NULL,
    stage_id TEXT,
    event_type TEXT NOT NULL,
    event_message TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    metadata_json TEXT DEFAULT '{}',
    FOREIGN KEY (job_id) REFERENCES pipeline_jobs(job_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_pipeline_events_job_seq ON pipeline_events(job_id, seq_id);

CREATE TABLE IF NOT EXISTS verification_results (
    verification_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    stage_id TEXT,
    category TEXT NOT NULL,
    check_name TEXT NOT NULL,
    description TEXT NOT NULL,
    actual_result TEXT NOT NULL,
    expected_result TEXT NOT NULL,
    status TEXT NOT NULL,
    failure_explanation TEXT,
    timestamp TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES pipeline_jobs(job_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_verification_job ON verification_results(job_id);
CREATE INDEX IF NOT EXISTS idx_verification_status ON verification_results(status);
"""


def init_db(db_path: Path | None = None) -> Path:
    """Initialize SQLite database and create tables if they do not exist."""
    path = db_path or get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()
    return path


@contextmanager
def get_db_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys enabled and dict-like rows."""
    path = db_path or get_settings().db_path
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
