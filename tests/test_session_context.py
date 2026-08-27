"""Tests for deterministic active-session context."""

from datetime import date

import pytest

from app.models import (
    ConfidenceResult,
    CoverageResult,
    EvidencePackage,
    FormularyEvidence,
    MemberContext,
    PlanContext,
)
from app.services.session_context import (
    NoPreviousResponseError,
    SessionContextService,
)


def _response() -> CoverageResult:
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
    evidence = EvidencePackage(
        medication="Ozempic",
        member_context=member,
        plan_context=plan,
        formulary_evidence=FormularyEvidence(
            medication="Ozempic",
            plan_id="Plan_Gold",
            coverage_status="Covered",
            prior_authorization="Yes",
            rule_reason="Covered after documented plan requirements are met",
        ),
        evidence_sources=["data/formulary.csv"],
    )
    confidence = ConfidenceResult(
        exact_formulary_match_points=40,
        supporting_policy_points=30,
        no_evidence_conflicts_points=20,
        member_plan_resolved_points=10,
        score=100,
        meets_threshold=True,
        decision="respond",
    )
    return CoverageResult(
        coverage_status="Covered",
        plain_language_explanation=(
            "Covered after documented plan requirements are met"
        ),
        restrictions=["Prior authorization: Yes"],
        supporting_evidence=["data/formulary.csv"],
        confidence=confidence,
        recommended_next_steps=["Review the cited evidence."],
        evidence_package=evidence,
    )


def test_follow_up_requires_a_previous_response() -> None:
    context = SessionContextService()

    with pytest.raises(NoPreviousResponseError, match="previous coverage response"):
        context.simplify_previous_response("Explain that more simply")


def test_simplification_preserves_validated_result_and_evidence() -> None:
    context = SessionContextService()
    original = _response()
    context.remember("Is Ozempic covered?", original)

    simplified = context.simplify_previous_response(
        "Can you explain that more simply?"
    )

    assert simplified.plain_language_explanation == (
        "Ozempic is Covered under plan Plan_Gold. "
        "Reason: Covered after documented plan requirements are met"
    )
    assert simplified.coverage_status == original.coverage_status
    assert simplified.restrictions == original.restrictions
    assert simplified.supporting_evidence == original.supporting_evidence
    assert simplified.confidence == original.confidence
    assert simplified.evidence_package == original.evidence_package
    assert simplified.escalation == original.escalation
    assert context.previous_questions == [
        "Is Ozempic covered?",
        "Can you explain that more simply?",
    ]


def test_session_keeps_a_copy_of_the_original_response() -> None:
    context = SessionContextService()
    original = _response()
    context.remember("Is Ozempic covered?", original)
    original.supporting_evidence.append("changed-after-storage")

    assert context.last_response is not None
    assert context.last_response.supporting_evidence == ["data/formulary.csv"]
    assert context.history[0].response.supporting_evidence == [
        "data/formulary.csv"
    ]


def test_session_keeps_ordered_timestamped_question_response_turns() -> None:
    context = SessionContextService()
    context.remember("Is Ozempic covered?", _response())
    context.remember("What are the restrictions?", _response())

    assert [turn.question for turn in context.history] == [
        "Is Ozempic covered?",
        "What are the restrictions?",
    ]
    assert all(turn.created_at.tzinfo is not None for turn in context.history)
    assert all(turn.response.coverage_status == "Covered" for turn in context.history)


def test_simplification_is_added_as_a_new_conversation_turn() -> None:
    context = SessionContextService()
    context.remember("Is Ozempic covered?", _response())

    context.simplify_previous_response("Can you explain that more simply?")

    assert len(context.history) == 2
    assert context.history[-1].question == "Can you explain that more simply?"
    assert context.history[0].response.plain_language_explanation == (
        "Covered after documented plan requirements are met"
    )


def test_clear_removes_all_active_session_context() -> None:
    context = SessionContextService()
    context.remember("Is Ozempic covered?", _response())

    context.clear()

    assert context.previous_questions == []
    assert context.history == []
    assert context.last_response is None


def test_empty_questions_are_rejected() -> None:
    context = SessionContextService()

    with pytest.raises(ValueError, match="non-empty"):
        context.remember("  ", _response())
