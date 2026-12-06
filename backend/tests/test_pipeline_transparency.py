"""Tests for Live Pipeline Transparency, Verification Center, Recovery, and SSE."""

from __future__ import annotations

import fitz
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.database import pipeline_repo as prepo
from app.services.generation.ollama_client import set_ollama_service
from tests.conftest import MockOllamaService, make_sample_pdf_bytes


def test_ingestion_creates_10_stages_and_verifications(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf_bytes(
        [
            "GARDM Live Pipeline tracks every stage from upload to readiness.",
            "Page two verifies chunking, BGE embeddings, vector index, and BM25.",
        ]
    )
    resp = client.post(
        "/api/documents/upload",
        files=[("files", ("pipeline_doc.pdf", pdf_bytes, "application/pdf"))],
    )
    assert resp.status_code == 201
    doc_id = resp.json()["documents"][0]["document_id"]

    jobs = client.get("/api/pipeline/jobs", params={"job_type": "ingestion"}).json()
    assert len(jobs) == 1
    job = jobs[0]
    assert job["document_id"] == doc_id
    assert job["overall_status"] == "Verified"
    assert job["progress_percent"] == 100.0
    assert len(job["stages"]) == 10
    assert all(s["stage_status"] in {"Completed", "Verified"} for s in job["stages"])

    events = client.get(f"/api/pipeline/jobs/{job['job_id']}/events").json()
    assert len(events) >= 10
    # Test Last-Event-ID / after_seq_id replay filtering
    mid_seq = events[3]["seq_id"]
    tail_events = client.get(
        f"/api/pipeline/jobs/{job['job_id']}/events",
        params={"after_seq_id": mid_seq},
    ).json()
    assert all(e["seq_id"] > mid_seq for e in tail_events)

    ver_summary = client.get("/api/verification/summary").json()
    assert ver_summary["total_checks"] >= 6
    assert ver_summary["passed"] >= 6
    assert ver_summary["failed"] == 0


def test_qa_creates_13_stages_and_citation_verification(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf_bytes(
        ["GARDM uses Qwen3 4B and hybrid retrieval with BGE and BM25."]
    )
    up = client.post(
        "/api/documents/upload",
        files=[("files", ("qa_doc.pdf", pdf_bytes, "application/pdf"))],
    )
    doc_id = up.json()["documents"][0]["document_id"]

    chat = client.post(
        "/api/chat",
        json={
            "question": "How does GARDM use Qwen3 4B and hybrid retrieval with BGE and BM25?",
            "document_ids": [doc_id],
        },
    )
    assert chat.status_code == 200

    qa_jobs = client.get("/api/pipeline/jobs", params={"job_type": "qa"}).json()
    assert len(qa_jobs) == 1
    job = qa_jobs[0]
    assert job["overall_status"] == "Verified"
    assert len(job["stages"]) == 13

    ver = client.get(f"/api/pipeline/verification/{job['job_id']}").json()
    assert any(v["check_name"] == "citation_metadata_validation" for v in ver)


def test_empty_pdf_fails_extraction_and_supports_retry_limit(client: TestClient) -> None:
    # Create valid 1-page PDF with no text
    doc = fitz.open()
    doc.new_page()
    empty_pdf = doc.tobytes()
    doc.close()

    resp = client.post(
        "/api/documents/upload",
        files=[("files", ("blank.pdf", empty_pdf, "application/pdf"))],
    )
    assert resp.status_code == 201
    assert resp.json()["documents"][0]["processing_status"] == "Failed"

    jobs = client.get("/api/pipeline/jobs", params={"status": "Failed"}).json()
    assert len(jobs) == 1
    job_id = jobs[0]["job_id"]
    assert jobs[0]["current_stage"] == "Text Extraction"

    # Retry 1 and Retry 2 (max_retries=2), then 3rd retry returns 409
    r1 = client.post(f"/api/pipeline/jobs/{job_id}/retry")
    assert r1.status_code == 200
    r2 = client.post(f"/api/pipeline/jobs/{job_id}/retry")
    assert r2.status_code == 200
    r3 = client.post(f"/api/pipeline/jobs/{job_id}/retry")
    assert r3.status_code == 409


def test_cooperative_cancel_and_restart_recovery(
    client: TestClient, isolated_env: Settings
) -> None:
    job = prepo.create_job(
        job_type="ingestion",
        title="Simulated running job",
        overall_status="Running",
    )
    prepo.init_job_stages(job["job_id"], ["Document Upload", "PDF Validation"])
    prepo.update_stage(f"{job['job_id']}_s01", stage_status="Running")

    # Cooperative cancel sets cancel_requested
    cancel_resp = client.post(f"/api/pipeline/jobs/{job['job_id']}/cancel")
    assert cancel_resp.status_code == 200
    assert prepo.is_job_cancel_requested(job["job_id"]) is True

    # Simulate backend restart recovery
    recovered = prepo.recover_interrupted_jobs(isolated_env.db_path)
    assert recovered == 1
    after = prepo.get_job(job["job_id"])
    assert after is not None
    assert after["overall_status"] == "Failed"
    assert after["error_category"] == "process_interrupted"


def test_ollama_failure_recorded_in_qa_job(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf_bytes(["Local AI runs on Ollama."])
    up = client.post(
        "/api/documents/upload",
        files=[("files", ("ollama_test.pdf", pdf_bytes, "application/pdf"))],
    )
    doc_id = up.json()["documents"][0]["document_id"]

    set_ollama_service(MockOllamaService(available=False))
    resp = client.post(
        "/api/chat",
        json={"question": "Where does local AI run?", "document_ids": [doc_id]},
    )
    assert resp.status_code == 503

    qa_jobs = client.get("/api/pipeline/jobs", params={"job_type": "qa"}).json()
    assert len(qa_jobs) == 1
    assert qa_jobs[0]["overall_status"] == "Failed"
    assert qa_jobs[0]["current_stage"] == "LLM Generation"
