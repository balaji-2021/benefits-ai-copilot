"""Build deterministic coverage responses from completed service results."""

from app.models import (
    ConfidenceResult,
    CoverageResult,
    EscalationResult,
    EvidencePackage,
    FormularyEvidence,
)


def _restrictions(formulary: FormularyEvidence | None) -> list[str]:
    if formulary is None:
        return []

    fields = (
        ("Tier", formulary.tier),
        ("Prior authorization", formulary.prior_authorization),
        ("Step therapy", formulary.step_therapy),
        ("Quantity limit", formulary.quantity_limit),
    )
    return [f"{label}: {value}" for label, value in fields if value]


def _supporting_evidence(evidence: EvidencePackage) -> list[str]:
    sources = list(dict.fromkeys(evidence.evidence_sources))
    for document in (*evidence.policy_evidence, *evidence.benefit_evidence):
        source = document.source_path
        if document.page_number is not None:
            source = f"{source}, page {document.page_number}"
        if source not in sources:
            sources.append(source)
    return sources


def _standard_explanation(evidence: EvidencePackage) -> str:
    formulary = evidence.formulary_evidence
    if formulary is None:
        raise ValueError("A standard response requires exact formulary evidence")
    if formulary.rule_reason:
        return formulary.rule_reason
    return (
        f"The formulary lists {formulary.medication} as "
        f"{formulary.coverage_status} for plan {formulary.plan_id}."
    )


def build_coverage_response(
    evidence: EvidencePackage,
    confidence: ConfidenceResult,
    escalation: EscalationResult | None = None,
) -> CoverageResult:
    """Create a response using only supplied deterministic results."""
    formulary = evidence.formulary_evidence
    coverage_status = formulary.coverage_status if formulary is not None else None
    restrictions = _restrictions(formulary)
    supporting_evidence = _supporting_evidence(evidence)

    if escalation is not None:
        explanation = f"Escalation is required: {escalation.unresolved_issue}"
        next_steps = [
            f"Contact {escalation.recommended_support_destination.value}."
        ]
    else:
        if confidence.score < confidence.threshold or not confidence.meets_threshold:
            raise ValueError(
                "A below-threshold confidence result requires an escalation payload"
            )
        explanation = _standard_explanation(evidence)
        next_steps = ["Review the cited evidence and documented plan requirements."]

    return CoverageResult(
        coverage_status=coverage_status,
        plain_language_explanation=explanation,
        restrictions=restrictions,
        supporting_evidence=supporting_evidence,
        confidence=confidence,
        recommended_next_steps=next_steps,
        evidence_package=evidence,
        escalation=escalation,
    )
