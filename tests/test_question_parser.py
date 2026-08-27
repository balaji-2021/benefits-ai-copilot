"""Tests for conservative deterministic medication-question parsing."""

import pytest

from app.services.question_parser import (
    AmbiguousMedicationQuestionError,
    MedicationQuestionNotResolvedError,
    parse_medication_question,
)


@pytest.mark.parametrize(
    ("question", "medication", "intent"),
    [
        ("Is Ozempic covered?", "Ozempic", "coverage_lookup"),
        ("Does ozempic require prior authorization?", "Ozempic", "prior_authorization"),
        ("Do I need step therapy for Jardiance?", "Jardiance", "step_therapy"),
        ("What is the quantity limit for Farxiga?", "Farxiga", "quantity_limit"),
        ("Are there alternatives to Wegovy?", "Wegovy", "alternatives"),
        ("What is Metformin HCl used for?", "Metformin", "medication_education"),
        ("OZEMPIC", "Ozempic", "coverage_lookup"),
    ],
)
def test_extracts_configured_medication_and_intent(
    question: str,
    medication: str,
    intent: str,
) -> None:
    parsed = parse_medication_question(question)

    assert parsed.medication == medication
    assert parsed.detected_intent == intent


def test_medical_advice_intent_sets_escalation_signal() -> None:
    parsed = parse_medication_question("Should I take Ozempic?")

    assert parsed.detected_intent == "medical_advice"
    assert parsed.escalation_signals.medical_advice_request is True


def test_multi_medication_treatment_question_routes_without_selecting_a_drug() -> None:
    parsed = parse_medication_question(
        "Can I take Wegovy instead of Ozempic?"
    )

    assert parsed.medication is None
    assert parsed.medications == ("Ozempic", "Wegovy")
    assert parsed.detected_intent == "medical_advice"
    assert parsed.escalation_signals.medical_advice_request is True


@pytest.mark.parametrize(
    "question",
    [
        "Is Ozempik covered?",
        "Is semaglutide covered?",
        "Is Ozempically covered?",
        "",
        None,
    ],
)
def test_unresolved_questions_are_not_guessed(question: object) -> None:
    with pytest.raises(MedicationQuestionNotResolvedError):
        parse_medication_question(question)


def test_multiple_medications_are_reported_as_ambiguous() -> None:
    with pytest.raises(
        AmbiguousMedicationQuestionError,
        match="multiple medications: Ozempic, Wegovy",
    ):
        parse_medication_question("Is Ozempic or Wegovy covered?")


def test_overlapping_aliases_resolve_to_one_canonical_medication() -> None:
    parsed = parse_medication_question("Is Metformin Hydrochloride covered?")

    assert parsed.medication == "Metformin"


def test_follow_up_inherits_validated_context_medication() -> None:
    parsed = parse_medication_question(
        "What are the alternatives under my plan?",
        context_medication="Ozempic",
    )

    assert parsed.medication == "Ozempic"
    assert parsed.medications == ("Ozempic",)
    assert parsed.detected_intent == "alternatives"


def test_explicit_medication_overrides_conversation_context() -> None:
    parsed = parse_medication_question(
        "Is Wegovy covered?",
        context_medication="Ozempic",
    )

    assert parsed.medication == "Wegovy"


def test_unsupported_context_medication_is_not_guessed() -> None:
    with pytest.raises(MedicationQuestionNotResolvedError):
        parse_medication_question(
            "What are the alternatives?",
            context_medication="Unknown medication",
        )


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("Does my plan include pharmacy benefits?", "plan_pharmacy_benefits"),
        ("Does my plan include pharmacy coverage?", "plan_pharmacy_benefits"),
        ("How does step therapy work?", "plan_step_therapy"),
        ("How do appeals work?", "plan_appeals_process"),
        ("What is an expedited review?", "plan_expedited_review"),
        ("What is my prescription copay?", "plan_unsupported"),
        ("Is GLP-1 covered under my plan?", "plan_glp1_coverage"),
    ],
)
def test_recognizes_supported_and_unsupported_plan_questions(
    question: str,
    intent: str,
) -> None:
    parsed = parse_medication_question(question)

    assert parsed.medication is None
    assert parsed.medications == ()
    assert parsed.detected_intent == intent
