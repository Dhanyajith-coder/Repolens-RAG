from pathlib import Path
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent


def _default_data_dir(project_dir: Path = PROJECT_DIR) -> Path:
    combined_data_dir = project_dir / "integration_output_combined"
    if combined_data_dir.is_dir():
        return combined_data_dir.resolve()
    return (project_dir / "backend" / "data").resolve()


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "RepoLens API"
    app_version: str = "1.0.0"
    repolens_env: str = "development"
    log_level: str = "INFO"

    # Prefer the combined local export when present; otherwise use bundled mock data.
    data_dir: Path = _default_data_dir()
    indexed_repositories_dir: Path = BACKEND_DIR / "indexed_repositories"
    chroma_persist_dir: Path = BACKEND_DIR / "chroma_db"
    sqlite_db_path: Optional[Path] = BACKEND_DIR / "conversations.db"

    @field_validator("data_dir", mode="before")
    @classmethod
    def resolve_data_dir(cls, value: Path | str) -> Path:
        path = Path(value)
        if not path.is_absolute():
            path = PROJECT_DIR / path
        return path.resolve()

    # Retrieval & RAG settings
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    enable_reranker: bool = True
    # Calibrated for the default MS MARCO CrossEncoder's adjusted scores.
    # Set lower when using another reranker model with a different score scale.
    min_rerank_score: float = -5.0
    default_top_k: int = 5
    default_token_budget: int = 2500

    # Ollama LLM settings
    ollama_base_url: str = "http://127.0.0.1:11436"
    ollama_model: str = "qwen2.5-coder:1.5b"
    ollama_temperature: float = 0.1
    ollama_timeout_seconds: float = 60.0

    # Caching & API settings
    cache_ttl_seconds: int = 300
    cors_origins: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


settings = Settings()
