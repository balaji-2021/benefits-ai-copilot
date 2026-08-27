"""Tests for safe, repeatable approved-document indexing."""

from pathlib import Path

import pytest

from app.retrieval.vector_store import build_vector_index, search_vector_index


class FakeCollection:
    def __init__(self, old_ids: list[str] | None = None) -> None:
        self.old_ids = old_ids or []
        self.upserts: list[dict[str, object]] = []
        self.deletes: list[list[str]] = []

    def get(self) -> dict[str, list[str]]:
        return {"ids": self.old_ids}

    def upsert(self, **kwargs: object) -> None:
        self.upserts.append(kwargs)

    def delete(self, *, ids: list[str]) -> None:
        self.deletes.append(ids)


class FakeClient:
    def __init__(self, collection: FakeCollection) -> None:
        self.collection = collection
        self.calls: list[dict[str, object]] = []

    def get_or_create_collection(self, **kwargs: object) -> FakeCollection:
        self.calls.append(kwargs)
        return self.collection

    def get_collection(self, **kwargs: object) -> FakeCollection:
        self.calls.append(kwargs)
        return self.collection


def _approved_directories(tmp_path: Path) -> tuple[Path, Path]:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    (policy_dir / "policy.md").write_text("Policy evidence text.", encoding="utf-8")
    (benefit_dir / "benefit.txt").write_text(
        "Benefit summary text.",
        encoding="utf-8",
    )
    return policy_dir, benefit_dir


def test_index_preserves_source_and_chunk_metadata(tmp_path: Path) -> None:
    policy_dir, benefit_dir = _approved_directories(tmp_path)
    collection = FakeCollection()
    client = FakeClient(collection)

    result = build_vector_index(
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        persist_directory=tmp_path / "vector_db",
        chunk_size=12,
        chunk_overlap=2,
        client_factory=lambda _: client,
    )

    assert result.document_count == 2
    assert result.chunk_count > 2
    metadata = collection.upserts[0]["metadatas"][0]
    assert metadata["filename"] in {"policy.md", "benefit.txt"}
    assert metadata["source_path"].startswith(str(tmp_path))
    assert metadata["page_number"] == "none"
    assert metadata["chunk_index"] == 0
    assert metadata["chunk_size"] == 12
    assert metadata["chunk_overlap"] == 2


def test_rebuild_uses_stable_ids_and_removes_only_stale_chunks(
    tmp_path: Path,
) -> None:
    policy_dir, benefit_dir = _approved_directories(tmp_path)
    first_collection = FakeCollection()
    build_vector_index(
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        persist_directory=tmp_path / "vector_db",
        client_factory=lambda _: FakeClient(first_collection),
    )
    first_ids = first_collection.upserts[0]["ids"]

    second_collection = FakeCollection([*first_ids, "stale-id"])
    build_vector_index(
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        persist_directory=tmp_path / "vector_db",
        client_factory=lambda _: FakeClient(second_collection),
    )

    assert second_collection.upserts[0]["ids"] == first_ids
    assert second_collection.deletes == [["stale-id"]]


def test_persist_directory_cannot_be_inside_evidence_directory(
    tmp_path: Path,
) -> None:
    policy_dir, benefit_dir = _approved_directories(tmp_path)

    with pytest.raises(ValueError, match="outside the approved evidence"):
        build_vector_index(
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_dir,
            persist_directory=policy_dir / "index",
            client_factory=lambda _: FakeClient(FakeCollection()),
        )


class FakeSearchCollection(FakeCollection):
    def __init__(self, results: dict[str, object]) -> None:
        super().__init__()
        self.results = results
        self.queries: list[dict[str, object]] = []

    def count(self) -> int:
        return len(self.results["documents"][0])

    def query(self, **kwargs: object) -> dict[str, object]:
        self.queries.append(kwargs)
        return self.results


def test_search_returns_ranked_chunks_with_preserved_citations(
    tmp_path: Path,
) -> None:
    policy_dir, benefit_dir = _approved_directories(tmp_path)
    source = str((policy_dir / "policy.md").resolve())
    collection = FakeSearchCollection(
        {
            "documents": [["Prior authorization evidence"]],
            "metadatas": [
                [
                    {
                        "filename": "policy.md",
                        "source_path": source,
                        "document_category": "policy",
                        "page_number": 2,
                        "chunk_index": 3,
                    }
                ]
            ],
            "distances": [[0.15]],
        }
    )

    results = search_vector_index(
        "Ozempic prior authorization",
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        persist_directory=tmp_path / "vector_db",
        client_factory=lambda _: FakeClient(collection),
    )

    assert results[0].content_text == "Prior authorization evidence"
    assert results[0].filename == "policy.md"
    assert results[0].source_path == source
    assert results[0].page_number == 2
    assert results[0].chunk_index == 3
    assert results[0].document_category == "policy"
    assert results[0].relevance_score == pytest.approx(0.85)


def test_search_discards_content_outside_approved_directories(
    tmp_path: Path,
) -> None:
    policy_dir, benefit_dir = _approved_directories(tmp_path)
    outside_path = tmp_path / "unapproved" / "notes.txt"
    collection = FakeSearchCollection(
        {
            "documents": [["Unapproved content"]],
            "metadatas": [
                [
                    {
                        "filename": "notes.txt",
                        "source_path": str(outside_path),
                        "document_category": "policy",
                        "page_number": "none",
                        "chunk_index": 0,
                    }
                ]
            ],
            "distances": [[0.01]],
        }
    )

    results = search_vector_index(
        "anything",
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        persist_directory=tmp_path / "vector_db",
        client_factory=lambda _: FakeClient(collection),
    )

    assert results == []


def test_search_validates_query_and_limit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        search_vector_index(" ", persist_directory=tmp_path)
    with pytest.raises(ValueError, match="greater than zero"):
        search_vector_index("appeals", limit=0, persist_directory=tmp_path)
