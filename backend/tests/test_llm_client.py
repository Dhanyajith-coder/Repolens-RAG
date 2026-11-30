import asyncio
from types import SimpleNamespace

import pytest

from app.errors import LLMUnavailableError
from app.services.llm_client import OllamaLLMClient, message_text


def test_message_text_normalization():
    assert message_text("hello") == "hello"
    assert message_text(SimpleNamespace(content="world")) == "world"
    assert message_text(SimpleNamespace(content=[{"text": "a"}, "b"])) == "ab"


def test_ollama_status_unreachable(monkeypatch):
    def fake_get(*args, **kwargs):
        raise ConnectionError("Connection refused")

    monkeypatch.setattr("app.services.llm_client.httpx.get", fake_get)
    client = OllamaLLMClient()
    status = client.status(force=True)

    assert status["reachable"] is False
    assert status["model_ready"] is False
    assert "ollama pull" in status["detail"]


def test_ollama_status_model_ready(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"models": [{"name": "qwen2.5-coder:1.5b"}]}

    monkeypatch.setattr("app.services.llm_client.httpx.get", lambda *a, **kw: FakeResponse())
    client = OllamaLLMClient()
    status = client.status(force=True)

    assert status["reachable"] is True
    assert status["model_ready"] is True


def test_ollama_generate_and_stream_with_mock_model(monkeypatch):
    class FakeModel:
        def invoke(self, messages):
            return SimpleNamespace(content="Mocked answer [C1]")

        async def astream(self, messages):
            yield SimpleNamespace(content="Mocked ")
            yield SimpleNamespace(content="stream [C1]")

    client = OllamaLLMClient()
    monkeypatch.setattr(
        client,
        "status",
        lambda force=False: {"reachable": True, "model_ready": True, "detail": ""},
    )
    monkeypatch.setattr(client, "_model", lambda: FakeModel())

    assert client.generate([]) == "Mocked answer [C1]"

    async def collect():
        return [chunk async for chunk in client.astream([])]

    assert asyncio.run(collect()) == ["Mocked ", "stream [C1]"]


def test_ollama_raises_when_unavailable(monkeypatch):
    client = OllamaLLMClient()
    monkeypatch.setattr(
        client,
        "status",
        lambda force=False: {
            "reachable": False,
            "model_ready": False,
            "detail": "Ollama offline",
        },
    )

    with pytest.raises(LLMUnavailableError):
        client.generate([])
