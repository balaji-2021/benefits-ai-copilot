"""Tests for validated LLM response composition and deterministic fallback."""

import json
from datetime import date

from app.llm.client import OpenAIRequestError
from app.models import (
    ConfidenceResult,
    EvidencePackage,
    FormularyEvidence,
    MemberContext,
    PlanContext,
)
from app.services.llm_response_builder import build_llm_coverage_response
from app.services.response_builder import build_coverage_response


class FakeClient:
    def __init__(self, output: str | None = None, error: Exception | None = None):
        self.output = output
        self.error = error
        self.prompts: list[str] = []

    def create_response(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        assert self.output is not None
        return self.output


def _inputs() -> tuple[EvidencePackage, ConfidenceResult]:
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
            tier="Tier 2",
            prior_authorization="Yes",
            rule_reason="Covered when documented plan requirements are met",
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
    return evidence, confidence


def _valid_output(explanation: str = "Ozempic is Covered for Plan_Gold.") -> str:
    return json.dumps(
        {
            "coverage_status": "Covered",
            "confidence_score": 100,
            "confidence_decision": "respond",
            "escalation_required": False,
            "explanation": explanation,
            "citations": ["data/formulary.csv"],
        }
    )


def test_valid_composition_changes_only_the_explanation() -> None:
    evidence, confidence = _inputs()
    deterministic = build_coverage_response(evidence, confidence)
    client = FakeClient(_valid_output())

    result = build_llm_coverage_response(
        "Is Ozempic covered?",
        evidence,
        confidence,
        None,
        client,
    )

    assert result.used_llm is True
    assert result.fallback_reason is None
    assert result.response.plain_language_explanation == (
        "Ozempic is Covered for Plan_Gold."
    )
    assert result.response.model_copy(
        update={
            "plain_language_explanation": (
                deterministic.plain_language_explanation
            )
        }
    ) == deterministic
    assert "Is Ozempic covered?" in client.prompts[0]
    assert '"score": 100' in client.prompts[0]


def test_client_failure_returns_unchanged_deterministic_response() -> None:
    evidence, confidence = _inputs()
    deterministic = build_coverage_response(evidence, confidence)
    client = FakeClient(error=OpenAIRequestError("safe API failure"))

    result = build_llm_coverage_response(
        "Is Ozempic covered?",
        evidence,
        confidence,
        None,
        client,
    )

    assert result.used_llm is False
    assert result.fallback_reason == "llm_request_failed"
    assert result.response == deterministic


def test_changed_deterministic_decision_is_rejected() -> None:
    evidence, confidence = _inputs()
    output = json.loads(_valid_output())
    output["coverage_status"] = "Not Covered"

    result = build_llm_coverage_response(
        "Is Ozempic covered?",
        evidence,
        confidence,
        None,
        FakeClient(json.dumps(output)),
    )

    assert result.used_llm is False
    assert result.fallback_reason == "llm_output_invalid"
    assert result.response.coverage_status == "Covered"


def test_unapproved_citation_is_rejected() -> None:
    evidence, confidence = _inputs()
    output = json.loads(_valid_output())
    output["citations"] = ["unapproved-policy.pdf"]

    result = build_llm_coverage_response(
        "Is Ozempic covered?",
        evidence,
        confidence,
        None,
        FakeClient(json.dumps(output)),
    )

    assert result.used_llm is False
    assert result.response.supporting_evidence == ["data/formulary.csv"]


def test_malformed_or_unsafe_output_falls_back() -> None:
    evidence, confidence = _inputs()

    malformed = build_llm_coverage_response(
        "Is Ozempic covered?",
        evidence,
        confidence,
        None,
        FakeClient("not json"),
    )
    unsafe = build_llm_coverage_response(
        "Is Ozempic covered?",
        evidence,
        confidence,
        None,
        FakeClient(_valid_output("We approve this medication.")),
    )

    assert malformed.used_llm is False
    assert unsafe.used_llm is False
    assert malformed.fallback_reason == "llm_output_invalid"
    assert unsafe.fallback_reason == "llm_output_invalid"
