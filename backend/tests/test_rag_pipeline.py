import asyncio

import pytest

from app.errors import RepositoryNotFoundError
from app.services.rag_pipeline import NO_CONTEXT_ANSWER, RagPipeline


class FakeLLM:
    def generate(self, messages):
        return "Login calls authenticate in src/auth.py:1-8 [C1]."

    async def astream(self, messages):
        for part in ["Login ", "calls ", "authenticate [C1]."]:
            yield part


def _fake_search(query, limit=5, repo_id=None):
    return [
        {
            "chunk_id": "chunk_001",
            "repo_id": repo_id or "repo_123",
            "file_path": "src/auth.py",
            "symbol_name": "login",
            "start_line": 1,
            "end_line": 8,
            "chunk_type": "code",
            "content": "def login(username, password): return authenticate(username, password)",
        }
    ]


def _fake_rerank(query, results, limit=5):
    return results[:limit]


def test_rag_pipeline_answer():
    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=_fake_search,
        rerank_fn=_fake_rerank,
    )
    result = pipeline.answer("How does login work?", repo_id="repo_123")

    assert result["repo_id"] == "repo_123"
    assert "[C1]" in result["answer"]
    assert len(result["citations"]) == 1
    assert result["validation"]["valid"] is True
    assert result["budget"]["chunks_selected"] == 1


def test_rag_pipeline_empty_search_skips_llm():
    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=lambda q, limit=5, repo_id=None: [],
        rerank_fn=_fake_rerank,
    )
    result = pipeline.answer("Something missing", repo_id="repo_123")
    assert result["answer"] == NO_CONTEXT_ANSWER
    assert result["citations"] == []


def test_rag_pipeline_stream_tokens():
    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=_fake_search,
        rerank_fn=_fake_rerank,
    )
    prepared = pipeline.prepare("How does login work?", repo_id="repo_123")

    async def collect():
        return [tok async for tok in pipeline.stream_tokens(prepared)]

    tokens = asyncio.run(collect())
    assert "".join(tokens) == "Login calls authenticate [C1]."


def test_rag_pipeline_unknown_repo():
    pipeline = RagPipeline(llm=FakeLLM(), search_fn=_fake_search, rerank_fn=_fake_rerank)
    with pytest.raises(RepositoryNotFoundError):
        pipeline.answer("hello", repo_id="does_not_exist")
