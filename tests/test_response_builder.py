"""Tests for deterministic coverage response construction."""

from datetime import date

import pytest

from app.models import (
    ConfidenceResult,
    EscalationPriority,
    EscalationResult,
    EvidencePackage,
    FormularyEvidence,
    MemberContext,
    PlanContext,
    PolicyEvidence,
    SupportDestination,
)
from app.services.response_builder import (
    build_coverage_response,
    build_plan_benefit_response,
)


def _confidence(score: int) -> ConfidenceResult:
    return ConfidenceResult(
        exact_formulary_match_points=40 if score >= 40 else 0,
        supporting_policy_points=30 if score >= 70 else 0,
        no_evidence_conflicts_points=20 if score >= 90 else 0,
        member_plan_resolved_points=10 if score == 100 else 0,
        score=score,
        meets_threshold=score >= 80,
        decision="respond" if score >= 80 else "escalate",
    )


def _evidence() -> EvidencePackage:
    member = MemberContext(
        member_id="M-1",
        member_name="Alex Smith",
        plan_id="Plan_Gold",
        plan_name="Gold Plan",
        active_plan=True,
    )
    plan = PlanContext(
        plan_id="Plan_Gold",
        plan_name="Gold Plan",
        plan_type="PPO",
        pharmacy_benefit_design="Integrated",
        formulary_name="Gold Formulary",
        effective_date=date(2026, 1, 1),
        status="Active",
    )
    return EvidencePackage(
        medication="Ozempic",
        member_context=member,
        plan_context=plan,
        formulary_evidence=FormularyEvidence(
            medication="Ozempic",
            plan_id="Plan_Gold",
            coverage_status="Covered",
            tier="Tier 3",
            prior_authorization="Yes",
            step_therapy="Yes",
            quantity_limit="4 pens per 28 days",
            rule_reason="Covered after failure of preferred therapies",
        ),
        policy_evidence=[
            PolicyEvidence(
                filename="policy.pdf",
                source_path="policy_documents/policy.pdf",
                document_category="policy",
                page_number=2,
                content_text="Retrieved policy text",
            )
        ],
        evidence_sources=["data/formulary.csv"],
    )


def test_standard_response_contains_every_required_field() -> None:
    evidence = _evidence()
    result = build_coverage_response(evidence, _confidence(100))

    assert result.coverage_status == "Covered"
    assert result.plain_language_explanation == (
        "Covered after failure of preferred therapies"
    )
    assert result.restrictions == [
        "Tier: Tier 3",
        "Prior authorization: Yes",
        "Step therapy: Yes",
        "Quantity limit: 4 pens per 28 days",
    ]
    assert result.supporting_evidence == [
        "data/formulary.csv",
        "policy_documents/policy.pdf, page 2",
    ]
    assert result.confidence.score == 100
    assert result.recommended_next_steps
    assert result.escalation is None


def test_standard_response_uses_only_formulary_facts_when_reason_is_missing() -> None:
    evidence = _evidence()
    evidence.formulary_evidence.rule_reason = None

    result = build_coverage_response(evidence, _confidence(100))

    assert result.plain_language_explanation == (
        "The formulary lists Ozempic as Covered for plan Plan_Gold."
    )


def test_alternatives_response_leads_with_plan_specific_alternatives() -> None:
    evidence = _evidence()
    evidence.formulary_evidence.covered_alternatives = "Metformin | Jardiance"

    result = build_coverage_response(
        evidence,
        _confidence(100),
        detected_intent="alternatives",
    )

    assert result.detected_intent == "alternatives"
    assert result.plain_language_explanation == (
        "For plan Plan_Gold, the formulary lists these covered alternatives to "
        "Ozempic: Metformin | Jardiance. Coverage does not establish whether "
        "an alternative is medically appropriate."
    )


def test_escalation_response_includes_required_escalation_fields() -> None:
    evidence = EvidencePackage(
        medication="Unknown",
        missing_evidence=["Formulary evidence"],
        evidence_sources=["data/formulary.csv"],
    )
    escalation = EscalationResult(
        member_question="Is Unknown covered?",
        detected_intent="coverage_lookup",
        medication="Unknown",
        evidence_retrieved=["data/formulary.csv"],
        confidence_score=20,
        reasons=["Required evidence is missing"],
        priority=EscalationPriority.MISSING_EVIDENCE,
        unresolved_issue="Required evidence is missing",
        recommended_support_destination=SupportDestination.MEMBER_SERVICES,
    )

    result = build_coverage_response(evidence, _confidence(20), escalation)

    assert result.coverage_status is None
    assert "Required evidence is missing" in result.plain_language_explanation
    assert result.escalation is not None
    assert result.escalation.reasons == ["Required evidence is missing"]
    assert result.escalation.unresolved_issue == "Required evidence is missing"
    assert result.escalation.recommended_support_destination is (
        SupportDestination.MEMBER_SERVICES
    )
    assert result.recommended_next_steps == ["Contact Member Services."]


def test_low_confidence_without_escalation_is_rejected() -> None:
    with pytest.raises(ValueError, match="requires an escalation payload"):
        build_coverage_response(_evidence(), _confidence(70))


def test_standard_response_without_formulary_evidence_is_rejected() -> None:
    evidence = _evidence()
    evidence.formulary_evidence = None

    with pytest.raises(ValueError, match="requires exact formulary evidence"):
        build_coverage_response(evidence, _confidence(100))


def test_plan_benefit_response_uses_plan_and_approved_summary_only() -> None:
    evidence = _evidence()
    evidence.medication = "Not applicable"
    evidence.formulary_evidence = None
    evidence.policy_evidence = []
    evidence.benefit_evidence = [
        PolicyEvidence(
            filename="Gold_Plan_Benefit_Summary.pdf",
            source_path="benefit_summaries/Gold_Plan_Benefit_Summary.pdf",
            document_category="benefit_summary",
            page_number=1,
            content_text="Pharmacy benefits are included.",
        )
    ]
    evidence.evidence_sources = ["data/health_plans.csv"]
    confidence = ConfidenceResult(
        exact_formulary_match_points=0,
        supporting_policy_points=0,
        no_evidence_conflicts_points=20,
        member_plan_resolved_points=10,
        score=30,
        meets_threshold=False,
        decision="escalate",
    )

    result = build_plan_benefit_response(evidence, confidence)

    assert result.coverage_status is None
    assert result.escalation is None
    assert result.plain_language_explanation == (
        "Gold Plan includes outpatient prescription drug coverage. "
        "Its pharmacy benefit design is: Integrated."
    )
    assert result.supporting_evidence == [
        "data/health_plans.csv",
        "benefit_summaries/Gold_Plan_Benefit_Summary.pdf, page 1",
    ]
