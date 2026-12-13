import sys
from pathlib import Path

from ingestion.file_content_extractor import (
    ExtractedFileContent,
    FileContentExtractionResult,
)
from storage.jsonl_exporter import export_jsonl_files

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.retrieval.data_loader import load_mock_data
from app.retrieval.keyword_search import keyword_search
from app.retrieval.schema_validator import validate_records
from app.services.rag_pipeline import RagPipeline


class FakeLLM:
    def generate(self, messages):
        # The answer must cite terms present in the evidence chunk
        # (def authenticate(user): return user) so the lexical-support
        # validator accepts it.  "authenticate" and "user" both appear in
        # the chunk content; that satisfies the ≥2-match / ≥35% threshold.
        # Using a single clause (no "and") avoids per-clause splitting issues.
        return "The authenticate function in src/service.py:1-2 [C1] returns user."


def test_exported_repository_flows_through_backend_to_cited_answer(
    tmp_path,
    monkeypatch,
):
    repo_id = "integration-repo"
    commit_sha = "a" * 40
    extraction = FileContentExtractionResult(
        extracted=[
            ExtractedFileContent(
                path="src/service.py",
                commit_sha=commit_sha,
                blob_sha="b" * 40,
                content="def authenticate(user):\n    return user\n",
                secret_findings=[],
            )
        ],
        excluded=[],
    )
    export_jsonl_files(extraction, repo_id, commit_sha, tmp_path)
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    data = load_mock_data(repo_id=repo_id)
    assert validate_records(
        data["chunks"],
        data["symbols"],
        data["relationships"],
    ) == []

    def search(query, limit=5, repo_id=None):
        return keyword_search(query, limit=limit, repo_id=repo_id)

    pipeline = RagPipeline(
        llm=FakeLLM(),
        search_fn=search,
        rerank_fn=lambda query, results, limit=5: results[:limit],
    )
    result = pipeline.answer(
        "Where is authenticate implemented?",
        repo_id=repo_id,
        use_graph=False,
    )

    assert result["citations"][0]["file_path"] == "src/service.py"
    assert result["validation"]["valid"] is True
    assert "[C1]" in result["answer"]
