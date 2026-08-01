"""Deterministic character-based chunking for loaded documents."""

from collections.abc import Iterable, Mapping
from typing import TypedDict


DEFAULT_CHUNK_SIZE = 700
DEFAULT_CHUNK_OVERLAP = 100


class DocumentChunk(TypedDict):
    """A deterministic text chunk with source citation metadata."""

    filename: str
    source_path: str
    document_category: str
    page_number: int | None
    chunk_index: int
    content_text: str


REQUIRED_DOCUMENT_FIELDS = frozenset(
    {
        "filename",
        "source_path",
        "document_category",
        "page_number",
        "content_text",
    }
)


def _validate_chunk_settings(chunk_size: int, overlap: int) -> None:
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int):
        raise TypeError("chunk_size must be an integer")
    if isinstance(overlap, bool) or not isinstance(overlap, int):
        raise TypeError("overlap must be an integer")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")
    if overlap < 0:
        raise ValueError("overlap must not be negative")
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")


def chunk_document(
    document: Mapping[str, object],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    """Split one loaded document record into deterministic character windows."""
    _validate_chunk_settings(chunk_size, overlap)

    missing_fields = sorted(REQUIRED_DOCUMENT_FIELDS.difference(document))
    if missing_fields:
        missing = ", ".join(missing_fields)
        raise ValueError(f"Document record is missing required fields: {missing}")

    content = document["content_text"]
    if not isinstance(content, str):
        raise TypeError("document content_text must be a string")

    step = chunk_size - overlap
    chunks: list[DocumentChunk] = []
    start = 0

    while start < len(content):
        end = min(start + chunk_size, len(content))
        chunk_text = content[start:end].strip()
        if chunk_text:
            chunks.append(
                {
                    "filename": str(document["filename"]),
                    "source_path": str(document["source_path"]),
                    "document_category": str(document["document_category"]),
                    "page_number": document["page_number"],
                    "chunk_index": len(chunks),
                    "content_text": chunk_text,
                }
            )

        if end == len(content):
            break
        start += step

    return chunks


def chunk_documents(
    documents: Iterable[Mapping[str, object]],
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    """Chunk document records in input order using the same settings."""
    _validate_chunk_settings(chunk_size, overlap)
    chunks: list[DocumentChunk] = []
    for document in documents:
        chunks.extend(
            chunk_document(
                document,
                chunk_size=chunk_size,
                overlap=overlap,
            )
        )
    return chunks
