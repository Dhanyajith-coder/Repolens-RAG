from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]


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

    # DATA_DIR can select an exported JSONL bundle; defaults preserve backend/data.
    data_dir: Path = BACKEND_DIR / "data"
    chroma_persist_dir: Path = BACKEND_DIR / "chroma_db"
    sqlite_db_path: Optional[Path] = BACKEND_DIR / "conversations.db"

    # Retrieval & RAG settings
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    enable_reranker: bool = True
    default_top_k: int = 5
    default_token_budget: int = 2500

    # Ollama LLM settings
    ollama_base_url: str = "http://localhost:11434"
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
