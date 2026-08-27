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
    *,
    detected_intent: str = "plan_overview",
    escalation: EscalationResult | None = None,
) -> CoverageResult:
    """Build a sourced plan-benefit explanation without a coverage decision."""
    if evidence.member_context is None or evidence.plan_context is None:
        raise ValueError("A plan-benefit response requires resolved member and plan context")
    if not evidence.benefit_evidence:
        raise ValueError("A plan-benefit response requires approved benefit evidence")
    plan = evidence.plan_context
    if detected_intent == "plan_glp1_coverage" and escalation is None:
        class_evidence = evidence.medication_class_evidence
        if class_evidence is None:
            raise ValueError("A GLP-1 plan answer requires class formulary evidence")
        covered = [
            entry for entry in class_evidence.formulary_entries
            if entry.coverage_status.casefold() == "covered"
        ]
        not_covered = [
            entry for entry in class_evidence.formulary_entries
            if entry.coverage_status.casefold() != "covered"
        ]
        details = []
        for entry in [*covered, *not_covered]:
            restrictions = []
            if entry.tier:
                restrictions.append(entry.tier)
            if entry.prior_authorization == "Yes":
                restrictions.append("prior authorization required")
            if entry.step_therapy == "Yes":
                restrictions.append("step therapy required")
            suffix = f" ({', '.join(restrictions)})" if restrictions else ""
            details.append(
                f"{entry.medication}: {entry.coverage_status}{suffix}"
            )
        explanation = (
            f"GLP-1 coverage under {plan.plan_name} varies by medication. "
            + "; ".join(details)
            + "."
        )
    else:
        explanation = None
    explanations = {
        "plan_overview": (
            f"{plan.plan_name} includes outpatient prescription drug coverage. "
            f"Its pharmacy benefit design is: {plan.pharmacy_benefit_design}."
        ),
        "plan_pharmacy_benefits": (
            f"Yes. {plan.plan_name} includes outpatient prescription drug coverage. "
            "Covered medications are identified in the plan formulary."
        ),
        "plan_drug_tiers": (
            "The plan uses Tier 1 for preferred first-line medications, Tier 2 "
            "for preferred covered medications, Tier 3 for higher-cost covered "
            "medications, and Excluded for medications outside the benefit."
        ),
        "plan_formulary": (
            "A formulary is the plan's list of covered medications. Medication-specific "
            "coverage is determined using the formulary and applicable policy documents."
        ),
        "plan_prior_authorization": (
            "Prior authorization requires the prescribing clinician to submit required "
            "clinical documentation before selected medications can be covered. "
            "Requirements may vary by plan."
        ),
        "plan_step_therapy": (
            "Step therapy may require trying one or more preferred medications before "
            "coverage is approved for certain higher-cost medications. A clinician may "
            "request an exception with supporting documentation."
        ),
        "plan_quantity_limits": (
            "A quantity limit is the maximum amount of a medication that may be dispensed "
            "during a specified period. Additional quantities require clinical review."
        ),
        "plan_exclusions": (
            "The standard plan benefit excludes prescription medications primarily "
            "indicated for weight management unless the member's benefit plan explicitly "
            "states otherwise."
        ),
        "plan_appeals_process": (
            "A member or prescribing clinician may request review of a pharmacy coverage "
            "decision. Standard appeals are generally reviewed within 30 calendar days "
            "after all required documentation is received. An appeal does not guarantee approval."
        ),
        "plan_expedited_review": (
            "Expedited review may be available when waiting for standard review could "
            "seriously affect the member's health. When approved for expedited review, "
            "decisions are generally issued within 72 hours."
        ),
    }
    if escalation is not None:
        explanation = f"The available plan documents could not fully answer this question: {escalation.unresolved_issue}"
    elif explanation is None:
        explanation = explanations.get(detected_intent)
        if explanation is None:
            raise ValueError("Unsupported plan-benefit intent")
    return CoverageResult(
        detected_intent=detected_intent,
        coverage_status=None,
        plain_language_explanation=explanation,
        restrictions=[],
        supporting_evidence=_supporting_evidence(evidence),
        confidence=confidence,
        recommended_next_steps=[
            f"Contact {escalation.recommended_support_destination.value}."
            if escalation is not None
            else "Review the cited plan document or contact Member Services for help."
        ],
        evidence_package=evidence,
        escalation=escalation,
    )
