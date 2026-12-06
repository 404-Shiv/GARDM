"""Local Ollama client for Qwen3 4B inference."""

from __future__ import annotations

import json
from typing import Any, Iterator

import requests

from app.core.config import get_settings


class OllamaError(RuntimeError):
    """Base error for Ollama communication."""


class OllamaUnavailableError(OllamaError):
    """Raised when Ollama daemon is not reachable."""


class ModelNotFoundError(OllamaError):
    """Raised when the configured model is not installed in Ollama."""


class LLMGenerationError(OllamaError):
    """Raised when generation fails or returns an incomplete response."""


class OllamaService:
    """HTTP client for local Ollama chat API."""

    def check_status(self) -> dict[str, Any]:
        settings = get_settings()
        url = f"{settings.ollama_base_url}/api/tags"
        try:
            resp = requests.get(url, timeout=3)
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", [])]
            target = settings.llm_model
            model_available = any(
                m == target or m.startswith(f"{target}:") or (":" not in target and m.startswith(f"{target}:"))
                for m in models
            )
            return {
                "ollama_available": True,
                "model_available": model_available,
                "installed_models": models,
                "configured_model": target,
                "message": (
                    f"Ollama is running and '{target}' is ready."
                    if model_available
                    else f"Ollama is running, but '{target}' is not installed. Run: ollama pull {target}"
                ),
            }
        except requests.RequestException as exc:
            return {
                "ollama_available": False,
                "model_available": False,
                "installed_models": [],
                "configured_model": settings.llm_model,
                "message": (
                    "Ollama is not running. Start Ollama to enable document question answering."
                ),
                "error": str(exc),
            }

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        settings = get_settings()
        url = f"{settings.ollama_base_url}/api/chat"
        payload = {
            "model": settings.llm_model,
            "stream": False,
            "think": False,
            "keep_alive": "15m",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": temperature if temperature is not None else settings.llm_temperature,
                "num_predict": max_tokens if max_tokens is not None else settings.llm_max_tokens,
                "num_ctx": 3072,
            },
        }
        try:
            resp = requests.post(url, json=payload, timeout=settings.llm_timeout_seconds)
        except requests.ConnectionError as exc:
            raise OllamaUnavailableError(
                "Ollama is not running. Start Ollama to enable document question answering."
            ) from exc
        except requests.Timeout as exc:
            raise LLMGenerationError(
                f"Ollama request timed out after {settings.llm_timeout_seconds}s."
            ) from exc
        except requests.RequestException as exc:
            raise LLMGenerationError(f"Ollama request failed: {exc}") from exc

        if resp.status_code == 404:
            raise ModelNotFoundError(
                f"Model '{settings.llm_model}' is not available in Ollama. Run: ollama pull {settings.llm_model}"
            )
        if resp.status_code >= 400:
            raise LLMGenerationError(
                f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}"
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise LLMGenerationError("Ollama returned invalid JSON.") from exc

        content = (data.get("message") or {}).get("content", "")
        if not content or not content.strip():
            raise LLMGenerationError("Ollama returned an empty response.")
        return content.strip()

    def stream_chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        settings = get_settings()
        url = f"{settings.ollama_base_url}/api/chat"
        payload = {
            "model": settings.llm_model,
            "stream": True,
            "think": False,
            "keep_alive": "15m",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": temperature if temperature is not None else settings.llm_temperature,
                "num_predict": max_tokens if max_tokens is not None else settings.llm_max_tokens,
                "num_ctx": 3072,
            },
        }
        try:
            with requests.post(
                url, json=payload, stream=True, timeout=settings.llm_timeout_seconds
            ) as resp:
                if resp.status_code == 404:
                    raise ModelNotFoundError(
                        f"Model '{settings.llm_model}' is not available in Ollama."
                    )
                if resp.status_code >= 400:
                    raise LLMGenerationError(
                        f"Ollama returned HTTP {resp.status_code}: {resp.text[:300]}"
                    )
                for line in resp.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except ValueError:
                        continue
                    token = (chunk.get("message") or {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break
        except requests.ConnectionError as exc:
            raise OllamaUnavailableError(
                "Ollama is not running. Start Ollama to enable document question answering."
            ) from exc
        except requests.Timeout as exc:
            raise LLMGenerationError(
                f"Ollama streaming timed out after {settings.llm_timeout_seconds}s."
            ) from exc


_ollama_service: OllamaService | None = None


def get_ollama_service() -> OllamaService:
    global _ollama_service
    if _ollama_service is None:
        _ollama_service = OllamaService()
    return _ollama_service


def set_ollama_service(service: OllamaService | None) -> None:
    global _ollama_service
    _ollama_service = service
