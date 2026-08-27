"""Tests for deterministic document chunking."""

import pytest

from app.retrieval.chunker import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    chunk_document,
    chunk_documents,
)


@pytest.fixture
def document() -> dict[str, object]:
    return {
        "filename": "coverage_policy.pdf",
        "source_path": "/project/policy_documents/coverage_policy.pdf",
        "document_category": "policy",
        "page_number": 3,
        "content_text": "abcdefghijklmnop",
    }


def test_default_chunk_size_is_within_initial_requested_range() -> None:
    assert 500 <= DEFAULT_CHUNK_SIZE <= 800
    assert 0 <= DEFAULT_CHUNK_OVERLAP < DEFAULT_CHUNK_SIZE


def test_chunking_is_deterministic_and_configurable(
    document: dict[str, object],
) -> None:
    first = chunk_document(document, chunk_size=6, overlap=2)
    second = chunk_document(document, chunk_size=6, overlap=2)

    assert first == second
    assert [chunk["content_text"] for chunk in first] == [
        "abcdef",
        "efghij",
        "ijklmn",
        "mnop",
    ]
    assert [chunk["chunk_index"] for chunk in first] == [0, 1, 2, 3]


def test_preserves_source_and_page_metadata(
    document: dict[str, object],
) -> None:
    chunks = chunk_document(document, chunk_size=8, overlap=2)

    for chunk in chunks:
        assert chunk["filename"] == document["filename"]
        assert chunk["source_path"] == document["source_path"]
        assert chunk["document_category"] == document["document_category"]
        assert chunk["page_number"] == document["page_number"]


def test_does_not_create_empty_chunks() -> None:
    empty_document = {
        "filename": "empty.txt",
        "source_path": "/project/policy_documents/empty.txt",
        "document_category": "policy",
        "page_number": None,
        "content_text": "   \n\t   ",
    }

    assert chunk_document(empty_document, chunk_size=4, overlap=1) == []


def test_whitespace_only_windows_do_not_create_index_gaps() -> None:
    sparse_document = {
        "filename": "sparse.txt",
        "source_path": "/project/policy_documents/sparse.txt",
        "document_category": "policy",
        "page_number": None,
        "content_text": "text        more",
    }

    chunks = chunk_document(sparse_document, chunk_size=4, overlap=0)

    assert [chunk["content_text"] for chunk in chunks] == ["text", "more"]
    assert [chunk["chunk_index"] for chunk in chunks] == [0, 1]


def test_short_document_creates_one_chunk(
    document: dict[str, object],
) -> None:
    chunks = chunk_document(document, chunk_size=100, overlap=20)

    assert len(chunks) == 1
    assert chunks[0]["content_text"] == document["content_text"]


def test_chunk_documents_preserves_document_order(
    document: dict[str, object],
) -> None:
    second_document = {
        **document,
        "filename": "benefit.txt",
        "document_category": "benefit_summary",
        "page_number": None,
        "content_text": "second",
    }

    chunks = chunk_documents(
        [document, second_document],
        chunk_size=100,
        overlap=0,
    )

    assert [chunk["filename"] for chunk in chunks] == [
        "coverage_policy.pdf",
        "benefit.txt",
    ]
    assert [chunk["chunk_index"] for chunk in chunks] == [0, 0]


@pytest.mark.parametrize(
    ("chunk_size", "overlap", "error", "message"),
    [
        (0, 0, ValueError, "chunk_size must be greater than zero"),
        (10, -1, ValueError, "overlap must not be negative"),
        (10, 10, ValueError, "overlap must be smaller than chunk_size"),
        (10, 11, ValueError, "overlap must be smaller than chunk_size"),
        (True, 0, TypeError, "chunk_size must be an integer"),
        (10, False, TypeError, "overlap must be an integer"),
    ],
)
def test_rejects_invalid_chunk_settings(
    document: dict[str, object],
    chunk_size: object,
    overlap: object,
    error: type[Exception],
    message: str,
) -> None:
    with pytest.raises(error, match=message):
        chunk_document(
            document,
            chunk_size=chunk_size,  # type: ignore[arg-type]
            overlap=overlap,  # type: ignore[arg-type]
        )


def test_reports_missing_document_metadata() -> None:
    with pytest.raises(
        ValueError,
        match=r"missing required fields:.*filename.*page_number",
    ):
        chunk_document(
            {
                "source_path": "/project/policy_documents/policy.txt",
                "document_category": "policy",
                "content_text": "content",
            }
        )


def test_requires_string_content(document: dict[str, object]) -> None:
    invalid_document = {**document, "content_text": None}

    with pytest.raises(TypeError, match=r"content_text must be a string"):
        chunk_document(invalid_document)
