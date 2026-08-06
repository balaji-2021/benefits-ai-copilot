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


def _standard_explanation(
    evidence: EvidencePackage,
    detected_intent: str,
) -> str:
    formulary = evidence.formulary_evidence
    if formulary is None:
        raise ValueError("A standard response requires exact formulary evidence")
    if detected_intent == "alternatives":
        if formulary.covered_alternatives:
            return (
                f"For plan {formulary.plan_id}, the formulary lists these "
                f"covered alternatives to {formulary.medication}: "
                f"{formulary.covered_alternatives}. Coverage does not establish "
                "whether an alternative is medically appropriate."
            )
        return (
            f"For plan {formulary.plan_id}, the formulary does not list covered "
            f"alternatives to {formulary.medication}."
        )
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
    *,
    detected_intent: str = "coverage_lookup",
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
        explanation = _standard_explanation(evidence, detected_intent)
        next_steps = ["Review the cited evidence and documented plan requirements."]

    return CoverageResult(
        detected_intent=detected_intent,
        coverage_status=coverage_status,
        plain_language_explanation=explanation,
        restrictions=restrictions,
        supporting_evidence=supporting_evidence,
        confidence=confidence,
        recommended_next_steps=next_steps,
        evidence_package=evidence,
        escalation=escalation,
    )


def build_plan_benefit_response(
    evidence: EvidencePackage,
    confidence: ConfidenceResult,
) -> CoverageResult:
    """Build a sourced plan-benefit explanation without a coverage decision."""
    if evidence.member_context is None or evidence.plan_context is None:
        raise ValueError("A plan-benefit response requires resolved member and plan context")
    if not evidence.benefit_evidence:
        raise ValueError("A plan-benefit response requires approved benefit evidence")
    if evidence.missing_evidence or evidence.evidence_conflicts:
        raise ValueError("A plan-benefit response requires complete, consistent evidence")

    plan = evidence.plan_context
    return CoverageResult(
        coverage_status=None,
        plain_language_explanation=(
            f"{plan.plan_name} includes this pharmacy benefit design: "
            f"{plan.pharmacy_benefit_design}."
        ),
        restrictions=[],
        supporting_evidence=_supporting_evidence(evidence),
        confidence=confidence,
        recommended_next_steps=["Review the cited plan benefit summary."],
        evidence_package=evidence,
        escalation=None,
    )
