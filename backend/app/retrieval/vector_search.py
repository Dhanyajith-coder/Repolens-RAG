from functools import lru_cache
from typing import Any, Dict, List, Optional

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from app.config import settings
from app.retrieval.data_loader import load_mock_data


@lru_cache(maxsize=1)
def get_embeddings() -> HuggingFaceEmbeddings:
    """Lazily load and cache the HuggingFace embedding model."""
    return HuggingFaceEmbeddings(model_name=settings.embedding_model_name)

def create_vector_database(force_refresh: bool = False) -> Chroma:
    """Create or load ChromaDB and remove outdated chunks when refreshing."""
    data = load_mock_data()

    vector_db = Chroma(
        collection_name="repolens_chunks",
        embedding_function=get_embeddings(),
        persist_directory=str(settings.chroma_persist_dir),
    )

    # Get IDs of chunks already stored in ChromaDB.
    existing = vector_db.get(include=[])
    existing_ids = set(existing.get("ids") or [])
    active_ids = {chunk["chunk_id"] for chunk in data["chunks"]}

    # Remove old stored chunks when a full refresh is requested.
    if force_refresh and existing_ids:
        vector_db.delete(ids=list(existing_ids))
        existing_ids.clear()
    elif existing_ids:
        stale_ids = existing_ids - active_ids
        if stale_ids:
            vector_db.delete(ids=sorted(stale_ids))
            existing_ids.difference_update(stale_ids)

    documents: List[str] = []
    metadatas: List[Dict[str, Any]] = []
    ids: List[str] = []

    for chunk in data["chunks"]:
        chunk_id = chunk["chunk_id"]

        # Skip chunks that are already stored.
        if chunk_id in existing_ids:
            continue

        documents.append(chunk["content"])
        metadatas.append(
            {
                "chunk_id": chunk_id,
                "repo_id": chunk["repo_id"],
                "commit_sha": chunk.get("commit_sha", ""),
                "blob_sha": chunk.get("blob_sha", ""),
                "file_path": chunk["file_path"],
                "symbol_name": chunk.get("symbol_name", ""),
                "start_line": int(chunk.get("start_line", 0)),
                "end_line": int(chunk.get("end_line", 0)),
                "chunk_type": chunk.get("chunk_type", "code"),
            }
        )
        ids.append(chunk_id)

    if documents:
        vector_db.add_texts(
            texts=documents,
            metadatas=metadatas,
            ids=ids,
        )

    return vector_db


def vector_search(
    query: str, limit: int = 5, repo_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Search code chunks based on semantic similarity."""
    if not query or not query.strip():
        return []

    vector_db = create_vector_database()
    search_filter = {"repo_id": repo_id} if repo_id else None

    results = vector_db.similarity_search_with_score(
        query,
        k=limit,
        filter=search_filter,
    )

    search_results: List[Dict[str, Any]] = []
    for document, score in results:
        search_results.append(
            {
                "content": document.page_content,
                "metadata": document.metadata,
                "score": float(score),
            }
        )

    return search_results
