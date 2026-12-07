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


class CondensationLLM(FakeLLM):
    def generate(self, messages):
        if any("Rewrite the latest user question" in str(message.content) for message in messages):
            return "Explain the login function in src/auth.py"
        return "Login calls authenticate [C1]."


def test_follow_up_query_is_condensed_for_retrieval():
    searched_queries = []
    reranked_queries = []

    def search(query, limit=5, repo_id=None):
        searched_queries.append((query, repo_id))
        return _fake_search(query, limit=limit, repo_id=repo_id)

    def rerank(query, results, limit=5):
        reranked_queries.append(query)
        return _fake_rerank(query, results, limit=limit)

    pipeline = RagPipeline(
        llm=CondensationLLM(),
        search_fn=search,
        rerank_fn=rerank,
    )
    history = [
        {"role": "user", "content": "Where is authentication implemented?"},
        {"role": "assistant", "content": "Authentication is in src/auth.py."},
    ]

    condensed = pipeline.condense_query(
        "Explain the login function.",
        "repo_123",
        history,
    )
    result = pipeline.answer(
        "Explain the login function.",
        repo_id="repo_123",
        history=history,
        condensed_query=condensed,
    )

    assert condensed == "Explain the login function in src/auth.py"
    assert searched_queries == [
        ("Explain the login function in src/auth.py", "repo_123")
    ]
    assert reranked_queries == ["Explain the login function in src/auth.py"]
    assert result["query"] == "Explain the login function."
    assert result["condensed_query"] == "Explain the login function in src/auth.py"
    assert "[C1]" in result["answer"]


def test_condensation_failure_falls_back_to_original_query():
    class FailingCondensationLLM(FakeLLM):
        def generate(self, messages):
            raise RuntimeError("LLM unavailable")

    pipeline = RagPipeline(llm=FailingCondensationLLM())
    original = "How does it work?"

    assert pipeline.condense_query(
        original,
        "repo_123",
        [
            {"role": "user", "content": "Where is authentication?"},
            {"role": "assistant", "content": "In src/auth.py."},
        ],
    ) == original


def test_first_message_is_not_condensed():
    class CountingLLM(FakeLLM):
        calls = 0

        def generate(self, messages):
            self.calls += 1
            return super().generate(messages)

    llm = CountingLLM()
    pipeline = RagPipeline(llm=llm)

    assert pipeline.condense_query(
        "How does login work?",
        "repo_123",
        [],
    ) == "How does login work?"
    assert pipeline.condense_query(
        "Where is it called?",
        "repo_123",
        [{"role": "user", "content": "Where is login defined?"}],
    ) == "Where is it called?"
    assert llm.calls == 0


def test_empty_condensation_result_falls_back_to_original_query():
    class EmptyCondensationLLM(FakeLLM):
        def generate(self, messages):
            return "  "

    pipeline = RagPipeline(llm=EmptyCondensationLLM())
    original = "Where is it called?"
    history = [
        {"role": "user", "content": "Where is login defined?"},
        {"role": "assistant", "content": "In src/auth.py."},
    ]

    assert pipeline.condense_query(original, "repo_123", history) == original
