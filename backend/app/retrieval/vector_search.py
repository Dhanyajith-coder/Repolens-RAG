from functools import lru_cache
from typing import Any, Dict, List, Optional

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from app.config import settings
from app.retrieval.data_loader import load_mock_data


@lru_cache(maxsize=1)
def get_embeddings() -> HuggingFaceEmbeddings:
    """Lazily load and cache the HuggingFace embedding model."""
    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model_name,
        model_kwargs={"local_files_only": True},
    )


def _open_vector_database() -> Chroma:
    return Chroma(
        collection_name="repolens_chunks",
        embedding_function=get_embeddings(),
        persist_directory=str(settings.chroma_persist_dir),
    )


def index_repository_chunks(
    chunks: List[Dict[str, Any]],
    vector_db: Optional[Chroma] = None,
    existing_ids: Optional[set[str]] = None,
) -> int:
    """Add repository chunks to the shared Chroma collection without reindexing others."""
    if not chunks:
        return 0

    database = vector_db or _open_vector_database()
    indexed_ids = (
        existing_ids
        if existing_ids is not None
        else set(database.get(include=[]).get("ids") or [])
    )
    documents: List[str] = []
    metadatas: List[Dict[str, Any]] = []
    ids: List[str] = []

    for chunk in chunks:
        chunk_id = chunk["chunk_id"]
        if chunk_id in indexed_ids:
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
        database.add_texts(texts=documents, metadatas=metadatas, ids=ids)
    return len(ids)


def replace_repository_chunks(
    chunks: List[Dict[str, Any]],
    repo_id: str,
    vector_db: Optional[Chroma] = None,
) -> int:
    """Replace one repository's vectors and restore its prior vectors on error."""
    if any(chunk.get("repo_id") != repo_id for chunk in chunks):
        raise ValueError("All chunks must belong to the repository being replaced.")

    database = vector_db or _open_vector_database()
    previous = database.get(
        where={"repo_id": repo_id},
        include=["documents", "metadatas"],
    )
    previous_ids = list(previous.get("ids") or [])
    previous_documents = list(previous.get("documents") or [])
    previous_metadatas = list(previous.get("metadatas") or [])
    new_ids = [chunk["chunk_id"] for chunk in chunks]

    try:
        if chunks:
            database.add_texts(
                texts=[chunk["content"] for chunk in chunks],
                metadatas=[
                    {
                        "chunk_id": chunk["chunk_id"],
                        "repo_id": repo_id,
                        "commit_sha": chunk.get("commit_sha", ""),
                        "blob_sha": chunk.get("blob_sha", ""),
                        "file_path": chunk["file_path"],
                        "symbol_name": chunk.get("symbol_name", ""),
                        "start_line": int(chunk.get("start_line", 0)),
                        "end_line": int(chunk.get("end_line", 0)),
                        "chunk_type": chunk.get("chunk_type", "code"),
                    }
                    for chunk in chunks
                ],
                ids=new_ids,
            )
        obsolete_ids = sorted(set(previous_ids) - set(new_ids))
        if obsolete_ids:
            database.delete(ids=obsolete_ids)
    except Exception:
        try:
            if previous_ids:
                database.add_texts(
                    texts=previous_documents,
                    metadatas=previous_metadatas,
                    ids=previous_ids,
                )
            introduced_ids = sorted(set(new_ids) - set(previous_ids))
            if introduced_ids:
                database.delete(ids=introduced_ids)
        except Exception:
            # Preserve the original indexing error; callers surface it and the
            # previous filesystem index remains available for manual recovery.
            pass
        raise
    return len(chunks)


def create_vector_database(force_refresh: bool = False) -> Chroma:
    """Create or load ChromaDB and remove outdated chunks when refreshing."""
    data = load_mock_data()

    vector_db = _open_vector_database()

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

    index_repository_chunks(data["chunks"], vector_db, existing_ids)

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
