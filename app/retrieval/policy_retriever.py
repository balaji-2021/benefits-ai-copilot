"""Conservative retrieval of citation-preserving policy evidence."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.models import PolicyEvidence
from app.retrieval.vector_store import VectorSearchResult, search_vector_index


@dataclass(frozen=True)
class RetrievedPolicyEvidence:
    """Policy evidence paired with ranking metadata, not an applicability decision."""

    evidence: PolicyEvidence
    relevance_score: float

    @property
    def content_text(self) -> str:
        return self.evidence.content_text

    @property
    def filename(self) -> str:
        return self.evidence.filename

    @property
    def page_number(self) -> int | None:
        return self.evidence.page_number

    @property
    def document_category(self) -> str:
        return self.evidence.document_category

    @property
    def source_path(self) -> str:
        return self.evidence.source_path

    @property
    def chunk_index(self) -> int | None:
        return self.evidence.chunk_index


def _policy_title(supporting_policy: str) -> str:
    return supporting_policy.rsplit("|", maxsplit=1)[-1].strip()


def _is_approved_policy_source(source_path: str, policy_dir: Path) -> bool:
    return Path(source_path).resolve().is_relative_to(policy_dir.resolve())


def retrieve_policy_evidence(
    query: str,
    *,
    supporting_policy: str | None = None,
    limit: int = 5,
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
    persist_directory: str | Path = "vector_db",
    search: Callable[..., list[VectorSearchResult]] = search_vector_index,
) -> list[RetrievedPolicyEvidence]:
    """Retrieve policy chunks without inferring policy applicability from rank."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if limit <= 0:
        raise ValueError("limit must be greater than zero")

    policy_path = Path(policy_dir)
    expected_title = (
        _policy_title(supporting_policy).casefold()
        if supporting_policy and supporting_policy.strip()
        else None
    )
    candidate_limit = limit * 5
    search_results = search(
        query,
        limit=candidate_limit,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_summary_dir,
        persist_directory=persist_directory,
    )

    retrieved: list[RetrievedPolicyEvidence] = []
    for result in search_results:
        if result.document_category != "policy":
            continue
        if not _is_approved_policy_source(result.source_path, policy_path):
            continue
        if expected_title is not None:
            filename_title = Path(result.filename).stem.casefold()
            if filename_title != expected_title:
                continue

        retrieved.append(
            RetrievedPolicyEvidence(
                evidence=PolicyEvidence(
                    filename=result.filename,
                    source_path=result.source_path,
                    document_category="policy",
                    page_number=result.page_number,
                    chunk_index=result.chunk_index,
                    content_text=result.content_text,
                ),
                relevance_score=result.relevance_score,
            )
        )

    return retrieved[:limit]
