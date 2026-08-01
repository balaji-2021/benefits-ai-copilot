"""Regression tests for deterministic evaluation case handling."""

from pathlib import Path

from app.models import EvidencePackage, FormularyEvidence
from scripts.run_evaluation import (
    _actual_outcome,
    _classify_intent,
    _failure_reasons,
    _plan_comparison_is_resolved,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_plan_comparison_resolves_synthetic_plan_display_names() -> None:
    question = "Is Ozempic covered differently under Gold PPO than Silver HMO?"

    assert _classify_intent(question) == "plan_comparison"
    assert _plan_comparison_is_resolved(
        question,
        "Ozempic",
        PROJECT_ROOT / "data",
    )


def test_restriction_lookup_reports_conditionally_covered() -> None:
    evidence = FormularyEvidence(
        medication="Ozempic",
        plan_id="Plan_Silver",
        coverage_status="Covered",
        tier="Tier 3",
        prior_authorization="Yes",
        step_therapy="No",
        quantity_limit="2 mg weekly",
        covered_alternatives="",
        rule_reason="Prior authorization applies",
        supporting_policy="GLP-1 Prior Authorization Policy",
    )
    package = EvidencePackage(
        medication="Ozempic",
        formulary_evidence=evidence,
    )

    assert _actual_outcome("prior_authorization", package) == "Conditionally Covered"
    assert _actual_outcome("quantity_limit", package) == "Conditionally Covered"


def test_non_applicable_confidence_does_not_override_correct_routing() -> None:
    failures = _failure_reasons(
        "Not Applicable",
        "Not Applicable",
        "Yes",
        "Yes",
        "Yes",
        "Yes",
        False,
        None,
        20,
    )

    assert failures == []
