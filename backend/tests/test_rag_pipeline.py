import asyncio

import pytest

from app.errors import RepositoryNotFoundError
from app.services import rag_pipeline as rag_pipeline_module
from app.services.rag_pipeline import (
    INSUFFICIENT_EVIDENCE_ANSWER,
    NO_CONTEXT_ANSWER,
    RagPipeline,
)


class FakeLLM:
    def generate(self, messages):
        return "Login calls authenticate in src/auth.py:1-8 [C1]."

    async def astream(self, messages):
        for part in ["Login ", "calls ", "authenticate [C1]."]:
            yield part


class ScriptedLLM:
    def __init__(self, answers=None, stream_answers=None):
        self.answers = list(answers or [])
        self.stream_answers = list(stream_answers or [])
        self.generate_messages = []
        self.stream_messages = []

    def generate(self, messages):
        self.generate_messages.append(messages)
        return self.answers.pop(0)

    async def astream(self, messages):
        self.stream_messages.append(messages)
        answer = self.stream_answers.pop(0)
        midpoint = max(1, len(answer) // 2)
        yield answer[:midpoint]
        yield answer[midpoint:]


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


def _pipeline_with_llm(llm):
    return RagPipeline(
        llm=llm,
        search_fn=_fake_search,
        rerank_fn=_fake_rerank,
    )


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


def test_configured_graph_hop_depth_reaches_existing_graph_traversal(monkeypatch):
    observed_depths = []
    monkeypatch.setattr(RagPipeline, "require_repository", lambda self, repo_id: None)
    monkeypatch.setattr(
        rag_pipeline_module,
        "_graph_symbols_for_chunks",
        lambda chunks, repo_id, depth: observed_depths.append(depth) or [],
    )
    pipeline = RagPipeline(search_fn=_fake_search, rerank_fn=_fake_rerank)

    pipeline.prepare(
        "How does login work?",
        repo_id="repo_123",
        graph_hop_depth=3,
    )

    assert observed_depths == [3]


def test_rag_pipeline_falls_back_when_optional_reranker_fails(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "enable_reranker", True)

    def fail_rerank(query, results, limit=5):
        raise RuntimeError("reranker model unavailable locally")

    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=_fake_search,
        rerank_fn=fail_rerank,
    )

    prepared = pipeline.prepare(
        "How does login work?",
        repo_id="repo_123",
        use_graph=False,
    )

    assert prepared["selected_chunks"][0]["chunk_id"] == "chunk_001"
    assert "def login" in prepared["context"]


def test_rag_pipeline_does_not_send_below_threshold_chunks_to_llm(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "enable_reranker", True)
    monkeypatch.setattr(settings, "min_rerank_score", -5.0)

    class CountingLLM(FakeLLM):
        def __init__(self):
            self.generate_count = 0

        def generate(self, messages):
            self.generate_count += 1
            return super().generate(messages)

    llm = CountingLLM()

    def low_relevance_rerank(query, results, limit=5):
        return [{**item, "rerank_score": -8.2} for item in results[:limit]]

    pipeline = RagPipeline(
        llm=llm,
        search_fn=_fake_search,
        rerank_fn=low_relevance_rerank,
    )

    result = pipeline.answer(
        "Where is the application entry point?",
        repo_id="repo_123",
        use_graph=False,
    )

    assert result["answer"] == NO_CONTEXT_ANSWER
    assert result["citations"] == []
    assert llm.generate_count == 0


def test_valid_initial_answer_does_not_retry():
    llm = ScriptedLLM(answers=["Login uses authenticate [C1]."])
    result = _pipeline_with_llm(llm).answer(
        "How does login work?",
        repo_id="repo_123",
        use_graph=False,
    )

    assert result["validation"]["valid"] is True
    assert result["validation"]["referenced"] == ["C1"]
    assert len(llm.generate_messages) == 1


def test_missing_citations_retry_once_with_context_and_citation_map():
    llm = ScriptedLLM(
        answers=[
            "Login calls authenticate.",
            "Login calls authenticate [C1].",
        ]
    )
    result = _pipeline_with_llm(llm).answer(
        "How does login work?",
        repo_id="repo_123",
        use_graph=False,
    )

    assert result["answer"] == "Login calls authenticate [C1]."
    assert result["validation"]["valid"] is True
    assert result["validation"]["referenced"] == ["C1"]
    assert len(llm.generate_messages) == 2
    retry_prompt = "\n".join(
        str(message.content) for message in llm.generate_messages[1]
    )
    assert "[C1] src/auth.py:1-8" in retry_prompt
    assert "Retrieved context" in retry_prompt
    assert "authenticate(username, password)" in retry_prompt
    assert "Do not invent citation IDs, file paths, or line numbers." in retry_prompt
    assert "Every factual sentence must end with a citation ID" in retry_prompt
    assert "Required format example:" in retry_prompt
    assert "context does not support a claim" in retry_prompt


def test_both_attempts_without_citations_return_insufficient_evidence():
    llm = ScriptedLLM(
        answers=[
            "Login calls authenticate.",
            "Login calls authenticate again.",
            "This third answer must not be used.",
        ]
    )
    result = _pipeline_with_llm(llm).answer(
        "How does login work?",
        repo_id="repo_123",
        use_graph=False,
    )

    assert result["answer"] == INSUFFICIENT_EVIDENCE_ANSWER
    assert result["validation"]["valid"] is True
    assert result["validation"]["referenced"] == []
    assert result["citations"] == []
    assert len(llm.generate_messages) == 2


def test_retry_with_unknown_citation_id_remains_invalid():
    llm = ScriptedLLM(
        answers=[
            "Login calls authenticate.",
            "Login calls authenticate [C99].",
        ]
    )
    result = _pipeline_with_llm(llm).answer(
        "How does login work?",
        repo_id="repo_123",
        use_graph=False,
    )

    assert result["answer"] == INSUFFICIENT_EVIDENCE_ANSWER
    assert result["validation"]["valid"] is True
    assert result["validation"]["referenced"] == []
    assert result["citations"] == []
    assert len(llm.generate_messages) == 2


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


def test_rag_pipeline_stream_retries_and_emits_only_the_validated_answer():
    initial = "Login calls authenticate."
    retry = "Login calls authenticate [C1]."
    llm = ScriptedLLM(stream_answers=[initial, retry])
    pipeline = _pipeline_with_llm(llm)
    prepared = pipeline.prepare(
        "How does login work?",
        repo_id="repo_123",
        use_graph=False,
    )

    async def collect():
        return [token async for token in pipeline.stream_tokens(prepared)]

    tokens = asyncio.run(collect())

    assert "".join(tokens) == retry
    assert len(llm.stream_messages) == 2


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


def test_search_results_are_filtered_to_the_selected_repository():
    def mixed_search(query, limit=5, repo_id=None):
        return [
            *_fake_search(query, limit, repo_id),
            {
                **_fake_search(query, limit, "another/repo")[0],
                "chunk_id": "foreign-chunk",
                "repo_id": "another/repo",
                "content": "def delete_everything(): pass",
            },
        ]

    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=mixed_search,
        rerank_fn=_fake_rerank,
    )
    prepared = pipeline.prepare("How does login work?", "repo_123", use_graph=False)
    assert all(item["repo_id"] == "repo_123" for item in prepared["selected_chunks"])


def test_rag_pipeline_retrieves_a_wider_candidate_pool_before_reranking():
    requested_limits = []

    def search(query, limit=5, repo_id=None):
        requested_limits.append(limit)
        return _fake_search(query, limit=limit, repo_id=repo_id)

    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=search,
        rerank_fn=_fake_rerank,
    )
    pipeline.prepare("How does login work?", "repo_123", top_k=5, use_graph=False)

    assert requested_limits == [30]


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
