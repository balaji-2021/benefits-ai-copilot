"""Persistent local vector index for approved evidence documents."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from app.retrieval.chunker import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    DocumentChunk,
    chunk_documents,
)
from app.retrieval.document_loader import load_approved_documents

DEFAULT_PERSIST_DIRECTORY = Path("vector_db")
DEFAULT_COLLECTION_NAME = "approved_evidence"
DEFAULT_BATCH_SIZE = 100


class VectorStoreError(RuntimeError):
    """Raised when the local vector index cannot be built."""


@dataclass(frozen=True)
class IndexBuildResult:
    """Summary of one completed, repeatable index build."""

    persist_directory: str
    collection_name: str
    document_count: int
    chunk_count: int


@dataclass(frozen=True)
class VectorSearchResult:
    """A ranked chunk citation; it does not represent a business-rule decision."""

    content_text: str
    filename: str
    page_number: int | None
    relevance_score: float
    document_category: str
    source_path: str
    chunk_index: int


def _persistent_client(path: Path) -> Any:
    try:
        import chromadb
    except ImportError:
        raise VectorStoreError(
            "ChromaDB is not installed. Install the runtime dependencies."
        ) from None
    return chromadb.PersistentClient(path=str(path))


def _chunk_id(chunk: DocumentChunk) -> str:
    identity = "\x1f".join(
        (
            chunk["source_path"],
            str(chunk["page_number"]),
            str(chunk["chunk_index"]),
        )
    )
    return sha256(identity.encode("utf-8")).hexdigest()


def _metadata(
    chunk: DocumentChunk,
    chunk_size: int,
    chunk_overlap: int,
) -> dict[str, str | int]:
    page_number: str | int = (
        chunk["page_number"] if chunk["page_number"] is not None else "none"
    )
    return {
        "filename": chunk["filename"],
        "source_path": chunk["source_path"],
        "document_category": chunk["document_category"],
        "page_number": page_number,
        "chunk_index": chunk["chunk_index"],
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
    }


def _batches(values: list[Any], batch_size: int) -> list[list[Any]]:
    return [
        values[start : start + batch_size]
        for start in range(0, len(values), batch_size)
    ]


def build_vector_index(
    *,
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
    persist_directory: str | Path = DEFAULT_PERSIST_DIRECTORY,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    batch_size: int = DEFAULT_BATCH_SIZE,
    client_factory: Callable[[Path], Any] = _persistent_client,
) -> IndexBuildResult:
    """Load, chunk, and upsert only documents from approved directories."""
    if not collection_name.strip():
        raise ValueError("collection_name must be a non-empty string")
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    policy_path = Path(policy_dir).resolve()
    benefit_path = Path(benefit_summary_dir).resolve()
    persist_path = Path(persist_directory).resolve()
    if persist_path.is_relative_to(policy_path) or persist_path.is_relative_to(
        benefit_path
    ):
        raise ValueError(
            "persist_directory must be outside the approved evidence directories"
        )

    documents = load_approved_documents(
        policy_dir=policy_path,
        benefit_summary_dir=benefit_path,
    )
    chunks = chunk_documents(
        documents,
        chunk_size=chunk_size,
        overlap=chunk_overlap,
    )
    ids = [_chunk_id(chunk) for chunk in chunks]
    metadatas = [
        _metadata(chunk, chunk_size, chunk_overlap) for chunk in chunks
    ]
    contents = [chunk["content_text"] for chunk in chunks]

    try:
        persist_path.mkdir(parents=True, exist_ok=True)
        client = client_factory(persist_path)
        collection = client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        old_ids = set(collection.get()["ids"])

        id_batches = _batches(ids, batch_size)
        metadata_batches = _batches(metadatas, batch_size)
        content_batches = _batches(contents, batch_size)
        for id_batch, metadata_batch, content_batch in zip(
            id_batches,
            metadata_batches,
            content_batches,
            strict=True,
        ):
            collection.upsert(
                ids=id_batch,
                metadatas=metadata_batch,
                documents=content_batch,
            )

        stale_ids = sorted(old_ids.difference(ids))
        for stale_batch in _batches(stale_ids, batch_size):
            collection.delete(ids=stale_batch)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VectorStoreError(
            "Unable to build the local approved-document vector index."
        ) from exc

    return IndexBuildResult(
        persist_directory=str(persist_path),
        collection_name=collection_name,
        document_count=len(documents),
        chunk_count=len(chunks),
    )


def _approved_source(
    source_path: str,
    policy_dir: Path,
    benefit_summary_dir: Path,
) -> bool:
    resolved_source = Path(source_path).resolve()
    return resolved_source.is_relative_to(
        policy_dir.resolve()
    ) or resolved_source.is_relative_to(benefit_summary_dir.resolve())


def search_vector_index(
    query: str,
    *,
    limit: int = 5,
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
    persist_directory: str | Path = DEFAULT_PERSIST_DIRECTORY,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    client_factory: Callable[[Path], Any] = _persistent_client,
) -> list[VectorSearchResult]:
    """Return approved source chunks without making business-rule decisions."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if limit <= 0:
        raise ValueError("limit must be greater than zero")

    persist_path = Path(persist_directory).resolve()
    try:
        client = client_factory(persist_path)
        collection = client.get_collection(name=collection_name)
        collection_count = collection.count()
        if collection_count == 0:
            return []
        raw_results = collection.query(
            query_texts=[query],
            n_results=collection_count,
            include=["documents", "metadatas", "distances"],
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise VectorStoreError(
            "Unable to search the local approved-document vector index."
        ) from exc

    documents = (raw_results.get("documents") or [[]])[0]
    metadatas = (raw_results.get("metadatas") or [[]])[0]
    distances = (raw_results.get("distances") or [[]])[0]
    results: list[VectorSearchResult] = []
    policy_path = Path(policy_dir)
    benefit_path = Path(benefit_summary_dir)

    for content, metadata, distance in zip(
        documents,
        metadatas,
        distances,
        strict=True,
    ):
        source_path = str(metadata.get("source_path", ""))
        category = str(metadata.get("document_category", ""))
        if not _approved_source(source_path, policy_path, benefit_path):
            continue
        if category not in {"policy", "benefit_summary"}:
            continue

        stored_page = metadata.get("page_number")
        page_number = None if stored_page == "none" else int(stored_page)
        relevance_score = max(0.0, min(1.0, 1.0 - float(distance)))
        results.append(
            VectorSearchResult(
                content_text=str(content),
                filename=str(metadata["filename"]),
                page_number=page_number,
                relevance_score=relevance_score,
                document_category=category,
                source_path=source_path,
                chunk_index=int(metadata["chunk_index"]),
            )
        )
        if len(results) == limit:
            break

    return results
