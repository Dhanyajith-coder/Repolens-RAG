"""Ollama chat client built on LangChain, with an explicit availability check."""

import time
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
from langchain_core.messages import BaseMessage

from app.config import settings
from app.errors import LLMUnavailableError


def message_text(message: Any) -> str:
    """Normalize LangChain message content to a plain string."""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                parts.append(str(block.get("text") or block.get("content") or ""))
        return "".join(parts)
    return "" if content is None else str(content)


class OllamaLLMClient:
    """Generate answers with the configured local Ollama model."""

    def __init__(self) -> None:
        self._status: Optional[Dict[str, Any]] = None
        self._status_at = 0.0

    def status(self, force: bool = False) -> Dict[str, Any]:
        """Report whether Ollama is reachable and the configured model exists."""
        now = time.monotonic()
        if not force and self._status is not None and now - self._status_at < 10:
            return self._status

        base = settings.ollama_base_url.rstrip("/")
        payload: Dict[str, Any] = {
            "reachable": False,
            "model": settings.ollama_model,
            "base_url": base,
            "models": [],
            "model_ready": False,
            "detail": "",
        }
        try:
            response = httpx.get(f"{base}/api/tags", timeout=2.0)
            response.raise_for_status()
            body = response.json()
            names = [item.get("name", "") for item in body.get("models", [])]
            payload["reachable"] = True
            payload["models"] = names
            wanted = settings.ollama_model
            payload["model_ready"] = wanted in names or any(
                name.split(":")[0] == wanted for name in names
            )
            if not payload["model_ready"]:
                payload["detail"] = (
                    f"Ollama is running but model '{wanted}' is not installed. "
                    f"Pull it with: ollama pull {wanted}"
                )
        except Exception as exc:
            payload["detail"] = (
                f"Ollama is not reachable at {base}. Install it from "
                "https://ollama.com/download, start the Ollama app, and run "
                f"`ollama pull {settings.ollama_model}`."
            )
            payload["error"] = str(exc)

        self._status = payload
        self._status_at = now
        return payload

    def ensure_ready(self) -> None:
        """Raise LLMUnavailableError when generation cannot proceed."""
        current = self.status()
        if not current["reachable"] or not current["model_ready"]:
            raise LLMUnavailableError(
                current["detail"] or "The configured Ollama model is unavailable."
            )

    def _model(self):
        from langchain_ollama import ChatOllama

        timeout = settings.ollama_timeout_seconds
        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=settings.ollama_temperature,
            client_kwargs={"timeout": timeout},
            sync_client_kwargs={"timeout": timeout},
            async_client_kwargs={"timeout": timeout},
        )

    def generate(self, messages: List[BaseMessage]) -> str:
        """Return a complete answer from Ollama."""
        self.ensure_ready()
        try:
            result = self._model().invoke(messages)
        except LLMUnavailableError:
            raise
        except Exception as exc:
            self._status = None
            raise LLMUnavailableError(
                f"Ollama generation failed for model '{settings.ollama_model}': {exc}"
            ) from exc
        return message_text(result)

    async def astream(self, messages: List[BaseMessage]) -> AsyncIterator[str]:
        """Yield answer text as Ollama produces it."""
        self.ensure_ready()
        try:
            async for chunk in self._model().astream(messages):
                text = message_text(chunk)
                if text:
                    yield text
        except LLMUnavailableError:
            raise
        except Exception as exc:
            self._status = None
            raise LLMUnavailableError(
                f"Ollama streaming failed for model '{settings.ollama_model}': {exc}"
            ) from exc
