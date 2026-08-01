"""Tests for application data-model contracts."""

from datetime import date

import pytest
from pydantic import ValidationError

from app.models import (
    ConfidenceResult,
    CoverageResult,
    EscalationPriority,
    EscalationResult,
    EvidencePackage,
    FormularyEvidence,
    MedicationEvidence,
    MemberContext,
    PlanContext,
    PolicyEvidence,
    SupportDestination,
)


def test_context_and_evidence_models_accept_documented_data() -> None:
    member = MemberContext(
        member_id="M-0001",
        member_name="John Doe",
        plan_id="Plan_Silver",
        plan_name="Silver HMO Synthetic Plan",
        active_plan=True,
    )
    plan = PlanContext(
        plan_id="Plan_Silver",
        plan_name="Silver HMO Synthetic Plan",
        plan_type="HMO",
        pharmacy_benefit_design="integrated pharmacy benefit",
        formulary_name="Silver Formulary",
        effective_date=date(2026, 1, 1),
        status="Active",
    )
    formulary = FormularyEvidence(
        medication="Ozempic",
        plan_id="Plan_Silver",
        coverage_status="Covered",
        tier="Tier 3",
        prior_authorization="Yes",
    )
    policy = PolicyEvidence(
        filename="policy.pdf",
        source_path="policy_documents/policy.pdf",
        document_category="policy",
        page_number=2,
        chunk_index=0,
        content_text="Retrieved policy text.",
    )
    medication = MedicationEvidence(
        medication="Ozempic",
        indication="Type 2 Diabetes",
    )

    package = EvidencePackage(
        medication="Ozempic",
        member_context=member,
        plan_context=plan,
        formulary_evidence=formulary,
        policy_evidence=[policy],
        medication_evidence=medication,
    )

    assert package.member_context == member
    assert package.policy_evidence[0].page_number == 2


def test_evidence_package_explicitly_defaults_optional_evidence() -> None:
    package = EvidencePackage(medication="Unknown")

    assert package.member_context is None
    assert package.plan_context is None
    assert package.formulary_evidence is None
    assert package.policy_evidence == []
    assert package.benefit_evidence == []
    assert package.medication_evidence is None
    assert package.evidence_conflicts == []
    assert package.missing_evidence == []


def test_confidence_model_records_but_does_not_calculate_score() -> None:
    confidence = ConfidenceResult(
        exact_formulary_match_points=40,
        supporting_policy_points=30,
        no_evidence_conflicts_points=20,
        member_plan_resolved_points=10,
        score=90,
        meets_threshold=True,
    )

    assert confidence.score == 90
    assert confidence.threshold == 80


def test_confidence_values_are_bounded() -> None:
    with pytest.raises(ValidationError):
        ConfidenceResult(
            exact_formulary_match_points=41,
            supporting_policy_points=30,
            no_evidence_conflicts_points=20,
            member_plan_resolved_points=10,
            score=101,
            meets_threshold=True,
        )


def test_escalation_model_contains_required_payload() -> None:
    escalation = EscalationResult(
        member_question="Is this medication covered?",
        detected_intent="Coverage Lookup",
        medication="Unknown Medication",
        member_plan="Plan_Gold",
        evidence_retrieved=["member_profiles.csv"],
        confidence_score=10,
        reasons=["Unsupported medication", "Missing evidence"],
        priority=EscalationPriority.MISSING_EVIDENCE,
        unresolved_issue="No approved medication evidence was found.",
        recommended_support_destination=SupportDestination.MEMBER_SERVICES,
    )

    assert escalation.required is True
    assert len(escalation.reasons) == 2


def test_coverage_result_allows_unavailable_status_with_escalation() -> None:
    confidence = ConfidenceResult(
        exact_formulary_match_points=0,
        supporting_policy_points=0,
        no_evidence_conflicts_points=20,
        member_plan_resolved_points=10,
        score=30,
        meets_threshold=False,
    )
    escalation = EscalationResult(
        member_question="Is this covered?",
        detected_intent="Coverage Lookup",
        evidence_retrieved=[],
        confidence_score=30,
        reasons=["Missing evidence"],
        priority=EscalationPriority.MISSING_EVIDENCE,
        unresolved_issue="Coverage evidence is unavailable.",
        recommended_support_destination=SupportDestination.MEMBER_SERVICES,
    )

    result = CoverageResult(
        coverage_status=None,
        plain_language_explanation="Coverage information is unavailable.",
        supporting_evidence=[],
        confidence=confidence,
        recommended_next_steps=["Contact Member Services."],
        evidence_package=EvidencePackage(
            medication="Unknown",
            missing_evidence=["Formulary evidence"],
        ),
        escalation=escalation,
    )

    assert result.coverage_status is None
    assert result.escalation is not None


def test_models_reject_undocumented_extra_fields() -> None:
    with pytest.raises(ValidationError):
        MedicationEvidence(
            medication="Ozempic",
            indication="Type 2 Diabetes",
            medical_advice="Take this medication",  # type: ignore[call-arg]
        )
