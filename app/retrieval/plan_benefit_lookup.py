"""Deterministic retrieval for approved plan-benefit question topics."""

from pathlib import Path

from app.models import EvidencePackage, PolicyEvidence
from app.retrieval.document_loader import load_document

PLAN_INTENT_DOCUMENTS = {
    "plan_prior_authorization": "GLP-1 Prior Authorization Policy.pdf",
    "plan_step_therapy": "Step Therapy Protocol.pdf",
    "plan_quantity_limits": "Quantity Limit Policy.pdf",
    "plan_exclusions": "Weight Management Medication Policy.pdf",
    "plan_appeals_process": "appeals_and_exceptions_guide.md",
    "plan_expedited_review": "appeals_and_exceptions_guide.md",
}


def add_plan_topic_evidence(
    evidence: EvidencePackage,
    intent: str,
    *,
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> EvidencePackage:
    """Add the approved policy for a supported plan topic, preserving citations."""
    filename = PLAN_INTENT_DOCUMENTS.get(intent)
    if filename is None:
        return evidence

    path = Path(policy_dir) / filename
    if not path.is_file():
        missing = [*evidence.missing_evidence, f"Plan topic document '{filename}'"]
        return evidence.model_copy(update={"missing_evidence": missing})

    records = load_document(
        path,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_summary_dir,
    )
    policy = [PolicyEvidence(**record) for record in records]
    sources = list(dict.fromkeys([*evidence.evidence_sources, str(path.resolve())]))
    return evidence.model_copy(
        update={"policy_evidence": policy, "evidence_sources": sources}
    )
