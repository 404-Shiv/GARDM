"""RAG evaluation routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.database import repositories as repo
from app.evaluation.evaluator import list_datasets, run_evaluation
from app.schemas.evaluation import EvaluationRunRequest, EvaluationRunResponse

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/datasets")
def get_datasets() -> dict[str, list[str]]:
    return {"datasets": list_datasets()}


@router.post("/run", response_model=EvaluationRunResponse)
def trigger_evaluation(payload: EvaluationRunRequest) -> EvaluationRunResponse:
    try:
        result = run_evaluation(
            dataset_name=payload.dataset_name,
            top_k=payload.top_k,
            use_llm=payload.use_llm,
        )
        return EvaluationRunResponse(**result)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/results")
def get_latest_results() -> dict:
    latest = repo.get_latest_evaluation_run()
    if latest is None:
        return {"has_results": False, "latest": None}
    return {"has_results": True, "latest": latest}


@router.get("/history")
def get_evaluation_history() -> list[dict]:
    return repo.list_evaluation_runs(limit=25)
