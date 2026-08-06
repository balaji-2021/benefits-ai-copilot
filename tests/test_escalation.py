"""Tests for deterministic escalation rules and payloads."""

from datetime import date

from app.models import (
    ConfidenceResult,
    EscalationPriority,
    EvidencePackage,
    FormularyEvidence,
    MemberContext,
    PlanContext,
    PolicyEvidence,
    SupportDestination,
)
from app.services.escalation import EscalationSignals, evaluate_escalation


def _confidence(score: int) -> ConfidenceResult:
    return ConfidenceResult(
        exact_formulary_match_points=40 if score >= 40 else 0,
        supporting_policy_points=30 if score >= 70 else 0,
        no_evidence_conflicts_points=20 if score in {20, 60, 90, 100} else 0,
        member_plan_resolved_points=10 if score in {10, 50, 80, 100} else 0,
        score=score,
        meets_threshold=score >= 80,
        decision="respond" if score >= 80 else "escalate",
    )


def _complete_evidence() -> EvidencePackage:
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
        ),
        policy_evidence=[
            PolicyEvidence(
                filename="policy.pdf",
                source_path="policy_documents/policy.pdf",
                document_category="policy",
                content_text="Policy evidence",
            )
        ],
        evidence_sources=["data/formulary.csv", "policy_documents/policy.pdf"],
    )


def test_no_trigger_returns_none() -> None:
    result = evaluate_escalation(
        "Is Ozempic covered?",
        "coverage_lookup",
        _complete_evidence(),
        _confidence(100),
    )

    assert result is None


def test_low_confidence_builds_required_payload() -> None:
    evidence = _complete_evidence()
    result = evaluate_escalation(
        "Is Ozempic covered?",
        "coverage_lookup",
        evidence,
        _confidence(70),
    )

    assert result is not None
    assert result.confidence_score == 70
    assert result.member_plan == "Plan_Gold"
    assert result.evidence_retrieved == evidence.evidence_sources
    assert result.priority is EscalationPriority.LOW_CONFIDENCE
    assert result.recommended_support_destination is (
        SupportDestination.HUMAN_SUPPORT_REPRESENTATIVE
    )


def test_all_request_triggers_are_recorded_in_priority_order() -> None:
    evidence = _complete_evidence()
    evidence.evidence_conflicts = ["Conflicting policy"]
    evidence.missing_evidence = ["Missing benefit summary"]
    signals = EscalationSignals(
        unsupported_medication=True,
        ambiguous_medication=True,
        medical_advice_request=True,
        dosage_request=True,
        appeal_or_grievance=True,
        legal_interpretation=True,
        coverage_approval_or_denial_request=True,
        prototype_limitation=True,
        high_risk_request=True,
    )

    result = evaluate_escalation(
        "Approve my dosage or I will appeal.",
        "multiple_restricted_intents",
        evidence,
        _confidence(70),
        signals,
    )

    assert result is not None
    assert result.priority is EscalationPriority.HIGH_RISK
    assert len(result.reasons) == 12
    assert result.reasons[0].startswith("High-risk")
    assert result.reasons[-1].startswith("Request requires capabilities")
    assert result.recommended_support_destination is (
        SupportDestination.HUMAN_SUPPORT_REPRESENTATIVE
    )


def test_missing_context_and_evidence_are_detected_from_package() -> None:
    evidence = EvidencePackage(
        medication="Unknown",
        missing_evidence=["Formulary evidence"],
        evidence_sources=["data/formulary.csv"],
    )

    result = evaluate_escalation(
        "Is this covered?",
        "coverage_lookup",
        evidence,
        _confidence(20),
        EscalationSignals(unsupported_medication=True),
    )

    assert result is not None
    assert result.priority is EscalationPriority.MISSING_EVIDENCE
    assert result.reasons == [
        "Required evidence is missing",
        "Member or plan context is unresolved",
        "Medication is unsupported",
        "Confidence score is below 80",
    ]
    assert result.recommended_support_destination is (
        SupportDestination.MEMBER_SERVICES
    )


def test_non_coverage_safety_routing_does_not_add_low_confidence() -> None:
    evidence = _complete_evidence()
    result = evaluate_escalation(
        "Can I take Wegovy instead of Ozempic?",
        "medical_advice",
        evidence,
        _confidence(20),
        EscalationSignals(medical_advice_request=True),
        confidence_applicable=False,
    )

    assert result is not None
    assert result.reasons == [
        "Medical advice request is outside the prototype scope"
    ]
    assert result.recommended_support_destination is (
        SupportDestination.HEALTHCARE_PROFESSIONAL
    )


def test_medical_and_dosage_requests_route_to_healthcare_professional() -> None:
    result = evaluate_escalation(
        "How much should I take?",
        "dosage_request",
        _complete_evidence(),
        _confidence(100),
        EscalationSignals(medical_advice_request=True, dosage_request=True),
    )

    assert result is not None
    assert result.priority is EscalationPriority.MEDICAL_ADVICE
    assert len(result.reasons) == 2
    assert result.recommended_support_destination is (
        SupportDestination.HEALTHCARE_PROFESSIONAL
    )


def test_appeal_and_legal_requests_route_to_member_services() -> None:
    result = evaluate_escalation(
        "Interpret the law for my appeal.",
        "appeal_and_legal",
        _complete_evidence(),
        _confidence(100),
        EscalationSignals(appeal_or_grievance=True, legal_interpretation=True),
    )

    assert result is not None
    assert result.priority is EscalationPriority.LEGAL_APPEAL_GRIEVANCE
    assert result.recommended_support_destination is SupportDestination.MEMBER_SERVICES
