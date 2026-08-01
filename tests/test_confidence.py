"""Tests for the fixed business-rule confidence score."""

from datetime import date

from app.models import (
    EvidencePackage,
    FormularyEvidence,
    MemberContext,
    PlanContext,
    PolicyEvidence,
)
from app.services.confidence import score_confidence


def _complete_package(*, conflicts: list[str] | None = None) -> EvidencePackage:
    member = MemberContext(
        member_id="M-0001",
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
    formulary = FormularyEvidence(
        medication="Ozempic",
        plan_id="Plan_Gold",
        coverage_status="Covered",
    )
    policy = PolicyEvidence(
        filename="policy.md",
        source_path="policy_documents/policy.md",
        document_category="policy",
        content_text="Approved policy evidence.",
    )
    return EvidencePackage(
        medication="Ozempic",
        member_context=member,
        plan_context=plan,
        formulary_evidence=formulary,
        policy_evidence=[policy],
        evidence_conflicts=conflicts or [],
    )


def test_complete_evidence_scores_100_and_responds() -> None:
    result = score_confidence(_complete_package())

    assert result.score == 100
    assert result.exact_formulary_match_points == 40
    assert result.supporting_policy_points == 30
    assert result.no_evidence_conflicts_points == 20
    assert result.member_plan_resolved_points == 10
    assert result.missing_components == []
    assert len(result.awarded_components) == 4
    assert result.decision == "respond"


def test_empty_evidence_only_awards_no_conflict_points() -> None:
    result = score_confidence(EvidencePackage(medication="Unknown"))

    assert result.score == 20
    assert result.awarded_components == ["No evidence conflicts"]
    assert result.missing_components == [
        "Exact formulary match",
        "Supporting policy retrieved",
        "Member and plan resolved",
    ]
    assert result.decision == "escalate"


def test_conflict_removes_exactly_20_points_at_response_threshold() -> None:
    result = score_confidence(_complete_package(conflicts=["Conflicting rows"]))

    assert result.score == 80
    assert result.no_evidence_conflicts_points == 0
    assert result.missing_components == ["No evidence conflicts"]
    assert result.meets_threshold is True
    assert result.decision == "respond"


def test_score_below_80_escalates() -> None:
    package = _complete_package()
    package.policy_evidence = []

    result = score_confidence(package)

    assert result.score == 70
    assert result.meets_threshold is False
    assert result.decision == "escalate"
