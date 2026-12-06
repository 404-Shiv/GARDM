"""Chat / RAG question answering routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.database import repositories as repo
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.embeddings.embedder import EmbeddingModelError
from app.services.generation.ollama_client import (
    LLMGenerationError,
    ModelNotFoundError,
    OllamaUnavailableError,
)
from app.services.generation.rag_service import answer_question, stream_question_sse

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest) -> ChatResponse:
    try:
        result = answer_question(
            question=payload.question,
            document_ids=payload.document_ids,
            top_k=payload.top_k,
            similarity_threshold=payload.similarity_threshold,
            temperature=payload.temperature,
        )
        return ChatResponse(**result)
    except (OllamaUnavailableError, ModelNotFoundError, EmbeddingModelError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/stream")
def chat_stream_endpoint(payload: ChatRequest) -> StreamingResponse:
    def event_gen():
        try:
            yield from stream_question_sse(
                question=payload.question,
                document_ids=payload.document_ids,
                top_k=payload.top_k,
                similarity_threshold=payload.similarity_threshold,
                temperature=payload.temperature,
            )
        except Exception as exc:
            import json
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.get("/history")
def get_chat_history(limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
    return repo.list_chat_history(limit=limit)


@router.delete("/history")
def delete_chat_history() -> dict[str, str]:
    repo.clear_chat_history()
    return {"status": "cleared"}
