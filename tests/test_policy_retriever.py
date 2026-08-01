"""Tests for conservative, citation-preserving policy retrieval."""

from pathlib import Path

import pytest

from app.retrieval.policy_retriever import retrieve_policy_evidence
from app.retrieval.vector_store import VectorSearchResult


def _result(
    path: Path,
    *,
    category: str = "policy",
    score: float = 0.8,
    page: int | None = 2,
    chunk: int = 3,
) -> VectorSearchResult:
    return VectorSearchResult(
        content_text="Retrieved policy text",
        filename=path.name,
        page_number=page,
        relevance_score=score,
        document_category=category,
        source_path=str(path.resolve()),
        chunk_index=chunk,
    )


def test_retriever_preserves_policy_citation_and_score(tmp_path: Path) -> None:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    source = policy_dir / "GLP-1 Prior Authorization Policy.pdf"
    calls: list[tuple[str, dict[str, object]]] = []

    def search(query: str, **kwargs: object) -> list[VectorSearchResult]:
        calls.append((query, kwargs))
        return [_result(source)]

    retrieved = retrieve_policy_evidence(
        "Ozempic prior authorization",
        supporting_policy="SHP-PA-001 | GLP-1 Prior Authorization Policy",
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        persist_directory=tmp_path / "vector_db",
        search=search,
    )

    assert retrieved[0].evidence.filename == source.name
    assert retrieved[0].evidence.source_path == str(source.resolve())
    assert retrieved[0].evidence.page_number == 2
    assert retrieved[0].evidence.chunk_index == 3
    assert retrieved[0].evidence.content_text == "Retrieved policy text"
    assert retrieved[0].relevance_score == pytest.approx(0.8)
    assert retrieved[0].filename == source.name
    assert retrieved[0].source_path == str(source.resolve())
    assert retrieved[0].page_number == 2
    assert retrieved[0].chunk_index == 3
    assert retrieved[0].content_text == "Retrieved policy text"
    assert retrieved[0].document_category == "policy"
    assert calls[0][0] == "Ozempic prior authorization"
    assert calls[0][1]["limit"] == 25


def test_exact_supporting_policy_filter_does_not_guess(tmp_path: Path) -> None:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    other_policy = policy_dir / "Quantity Limit Policy.pdf"

    retrieved = retrieve_policy_evidence(
        "Ozempic prior authorization",
        supporting_policy="GLP-1 Prior Authorization Policy",
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        search=lambda *args, **kwargs: [_result(other_policy, score=0.99)],
    )

    assert retrieved == []


def test_retriever_rejects_non_policy_and_unapproved_sources(
    tmp_path: Path,
) -> None:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    outside_dir = tmp_path / "unapproved"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    outside_dir.mkdir()

    retrieved = retrieve_policy_evidence(
        "appeals",
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        search=lambda *args, **kwargs: [
            _result(
                benefit_dir / "summary.pdf",
                category="benefit_summary",
            ),
            _result(outside_dir / "notes.md"),
        ],
    )

    assert retrieved == []


def test_low_relevance_score_is_preserved_not_used_as_business_rule(
    tmp_path: Path,
) -> None:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    source = policy_dir / "appeals_and_exceptions_guide.md"

    retrieved = retrieve_policy_evidence(
        "expedited review",
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        search=lambda *args, **kwargs: [_result(source, score=0.01)],
    )

    assert len(retrieved) == 1
    assert retrieved[0].relevance_score == pytest.approx(0.01)


@pytest.mark.parametrize(
    ("query", "expected_filename"),
    [
        ("Ozempic prior authorization", "GLP-1 Prior Authorization Policy.pdf"),
        ("step therapy", "Step Therapy Protocol.pdf"),
        ("quantity limits", "Quantity Limit Policy.pdf"),
        ("Wegovy exclusion", "Weight Management Medication Policy.pdf"),
        ("appeals", "appeals_and_exceptions_guide.md"),
        ("expedited review", "appeals_and_exceptions_guide.md"),
    ],
)
def test_required_policy_queries_return_traceable_chunks(
    tmp_path: Path,
    query: str,
    expected_filename: str,
) -> None:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    source = policy_dir / expected_filename
    observed_queries: list[str] = []

    def search(search_query: str, **kwargs: object) -> list[VectorSearchResult]:
        observed_queries.append(search_query)
        return [_result(source, score=0.42, page=1, chunk=0)]

    retrieved = retrieve_policy_evidence(
        query,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
        search=search,
    )

    assert observed_queries == [query]
    assert retrieved[0].content_text == "Retrieved policy text"
    assert retrieved[0].filename == expected_filename
    assert retrieved[0].page_number == 1
    assert retrieved[0].relevance_score == pytest.approx(0.42)
    assert retrieved[0].document_category == "policy"
    assert retrieved[0].source_path == str(source.resolve())


@pytest.mark.parametrize(
    ("query", "limit", "message"),
    [(" ", 5, "non-empty"), ("appeals", 0, "greater than zero")],
)
def test_retriever_validates_inputs(
    query: str,
    limit: int,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        retrieve_policy_evidence(query, limit=limit)
