"""Measurable RAG evaluation engine separating retrieval, generation, and citation quality."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.database import repositories as repo
from app.services.generation.rag_service import answer_question
from app.services.retrieval.hybrid_retriever import HybridRetriever


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def compute_token_f1(prediction: str, reference: str) -> float:
    pred_tokens = _tokenize_words(prediction)
    ref_tokens = _tokenize_words(reference)
    if not pred_tokens or not ref_tokens:
        return 0.0
    pred_set = set(pred_tokens)
    ref_set = set(ref_tokens)
    common = len(pred_set & ref_set)
    if common == 0:
        return 0.0
    precision = common / len(pred_set)
    recall = common / len(ref_set)
    return (2 * precision * recall) / (precision + recall)


def _is_chunk_relevant(chunk: dict[str, Any], case: dict[str, Any]) -> bool:
    rel_ids = set(case.get("relevant_chunk_ids") or [])
    if rel_ids:
        return chunk["chunk_id"] in rel_ids

    exp_doc = (case.get("expected_document") or "").strip().lower()
    exp_pages = set(int(p) for p in (case.get("expected_pages") or []))
    doc_match = not exp_doc or chunk["document_name"].strip().lower() == exp_doc
    page_match = not exp_pages or int(chunk["page_number"]) in exp_pages
    return doc_match and page_match


def list_datasets() -> list[str]:
    settings = get_settings()
    if not settings.datasets_dir.exists():
        return []
    return sorted(p.name for p in settings.datasets_dir.glob("*.json"))


def load_dataset(dataset_name: str) -> list[dict[str, Any]]:
    settings = get_settings()
    safe_name = Path(dataset_name).name
    path = settings.datasets_dir / safe_name
    if not path.exists():
        raise FileNotFoundError(f"Evaluation dataset '{safe_name}' not found.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) == 0:
        raise ValueError(f"Evaluation dataset '{safe_name}' is empty or invalid.")
    for idx, case in enumerate(data, start=1):
        if not isinstance(case, dict):
            raise ValueError(
                f"Evaluation dataset '{safe_name}' entry #{idx} must be a JSON object."
            )
        question = case.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(
                f"Evaluation dataset '{safe_name}' entry #{idx} is missing a non-empty 'question'."
            )
    return data


def run_evaluation(
    *,
    dataset_name: str = "default_dataset.json",
    top_k: int = 5,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Execute evaluation over a dataset and persist results."""
    settings = get_settings()
    cases = load_dataset(dataset_name)
    retriever = HybridRetriever()

    precisions: list[float] = []
    recalls: list[float] = []
    mrrs: list[float] = []
    hit_rates: list[float] = []
    answer_scores: list[float] = []
    cit_precisions: list[float] = []
    cit_recalls: list[float] = []
    grounded_scores: list[float] = []

    correct_answers = 0
    incorrect_answers = 0
    retrieval_failures = 0
    citation_failures = 0
    details: list[dict[str, Any]] = []

    for idx, case in enumerate(cases, start=1):
        question = case["question"]
        expected_answer = case.get("expected_answer", "")
        expected_pages = set(int(p) for p in (case.get("expected_pages") or []))
        expected_doc = (case.get("expected_document") or "").strip().lower()
        rel_ids = set(case.get("relevant_chunk_ids") or [])

        retrieved = retriever.retrieve(question, mode="hybrid", top_k=top_k)
        rel_flags = [_is_chunk_relevant(c, case) for c in retrieved]

        num_rel_retrieved = sum(1 for flag in rel_flags if flag)
        p_at_k = num_rel_retrieved / len(retrieved) if retrieved else 0.0
        total_expected = len(rel_ids) if rel_ids else max(1, len(expected_pages))
        r_at_k = min(1.0, num_rel_retrieved / total_expected) if retrieved else 0.0
        hit = 1.0 if num_rel_retrieved > 0 else 0.0

        rr = 0.0
        for rank, flag in enumerate(rel_flags, start=1):
            if flag:
                rr = 1.0 / rank
                break

        precisions.append(p_at_k)
        recalls.append(r_at_k)
        mrrs.append(rr)
        hit_rates.append(hit)

        retrieval_ok = hit > 0.0
        if not retrieval_ok:
            retrieval_failures += 1

        # Generation & Citation evaluation
        ans_score = 0.0
        cit_prec = 0.0
        cit_rec = 0.0
        grounded_val = 0.0
        answer_text = ""
        citations: list[dict[str, Any]] = []
        error_msg: str | None = None

        if use_llm:
            try:
                rag_out = answer_question(
                    question=question,
                    top_k=top_k,
                    persist_history=False,
                )
                answer_text = rag_out["answer"]
                citations = rag_out["citations"]
                ans_score = compute_token_f1(answer_text, expected_answer)
                grounded_val = 1.0 if rag_out["grounded"] else 0.0

                if citations:
                    matched_cits = sum(
                        1
                        for c in citations
                        if (not expected_doc or c["document_name"].strip().lower() == expected_doc)
                        and (not expected_pages or int(c["page_number"]) in expected_pages)
                    )
                    cit_prec = matched_cits / len(citations)
                    cited_pages = {
                        int(c["page_number"])
                        for c in citations
                        if not expected_doc or c["document_name"].strip().lower() == expected_doc
                    }
                    cit_rec = (
                        len(cited_pages & expected_pages) / len(expected_pages)
                        if expected_pages
                        else (1.0 if matched_cits > 0 else 0.0)
                    )
                else:
                    cit_prec = 0.0
                    cit_rec = 0.0
            except Exception as exc:
                error_msg = str(exc)
        else:
            # Retrieval-only mode
            ans_score = r_at_k
            cit_prec = p_at_k
            cit_rec = r_at_k
            grounded_val = 1.0 if retrieval_ok else 0.0

        answer_scores.append(ans_score)
        cit_precisions.append(cit_prec)
        cit_recalls.append(cit_rec)
        grounded_scores.append(grounded_val)

        is_correct = retrieval_ok and (ans_score >= 0.45 if use_llm else True)
        if is_correct:
            correct_answers += 1
        else:
            incorrect_answers += 1

        if cit_prec < 0.5 and retrieval_ok:
            citation_failures += 1

        details.append(
            {
                "case_index": idx,
                "question": question,
                "expected_document": case.get("expected_document"),
                "expected_pages": list(expected_pages),
                "retrieval_hit": retrieval_ok,
                "precision_at_k": round(p_at_k, 4),
                "recall_at_k": round(r_at_k, 4),
                "mrr": round(rr, 4),
                "answer_correctness": round(ans_score, 4),
                "citation_precision": round(cit_prec, 4),
                "citation_recall": round(cit_rec, 4),
                "grounded": bool(grounded_val),
                "answer_preview": answer_text[:250],
                "citations_count": len(citations),
                "error": error_msg,
            }
        )

    n = len(cases)
    metrics = {
        "precision_at_k": round(sum(precisions) / n, 4),
        "recall_at_k": round(sum(recalls) / n, 4),
        "mrr": round(sum(mrrs) / n, 4),
        "hit_rate_at_k": round(sum(hit_rates) / n, 4),
        "answer_correctness": round(sum(answer_scores) / n, 4),
        "citation_precision": round(sum(cit_precisions) / n, 4),
        "citation_recall": round(sum(cit_recalls) / n, 4),
        "groundedness": round(sum(grounded_scores) / n, 4),
    }

    overall_score = round(
        (
            metrics["hit_rate_at_k"] * 0.25
            + metrics["mrr"] * 0.15
            + metrics["answer_correctness"] * 0.35
            + metrics["citation_precision"] * 0.15
            + metrics["groundedness"] * 0.10
        )
        * 100,
        2,
    )

    run_id = f"eval_{uuid.uuid4().hex[:12]}"
    timestamp = repo.utc_now_iso()
    run_record = {
        "run_id": run_id,
        "test_dataset": Path(dataset_name).name,
        "total_questions": n,
        "correct_answers": correct_answers,
        "incorrect_answers": incorrect_answers,
        "retrieval_failures": retrieval_failures,
        "citation_failures": citation_failures,
        "overall_score": overall_score,
        "metrics": metrics,
        "details": details,
        "config": {
            "top_k": top_k,
            "use_llm": use_llm,
            "llm_model": settings.llm_model,
            "embedding_model": settings.embedding_model,
            "chunk_size_tokens": settings.chunk_size_tokens,
            "chunk_overlap_tokens": settings.chunk_overlap_tokens,
            "rrf_constant": settings.rrf_constant,
        },
        "timestamp": timestamp,
    }

    repo.save_evaluation_run(run_record)
    settings.results_dir.mkdir(parents=True, exist_ok=True)
    (settings.results_dir / f"{run_id}.json").write_text(
        json.dumps(run_record, indent=2), encoding="utf-8"
    )
    return run_record
