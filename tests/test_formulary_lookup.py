"""Tests for exact plan-specific formulary lookup."""

import pandas as pd
import pytest

from app.retrieval.formulary_lookup import (
    FORMULARY_RESULT_COLUMNS,
    AmbiguousFormularyMatchError,
    MedicationNotFoundError,
    MedicationUnavailableForPlanError,
    lookup_formulary,
)


@pytest.fixture
def formulary() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "medication": "Ozempic",
                "plan_id": "Plan_Gold",
                "coverage_status": "Covered",
                "tier": "Tier 2",
                "prior_authorization": "Yes",
                "step_therapy": "Yes",
                "quantity_limit": "4 pens per 28 days",
                "covered_alternatives": "Metformin",
                "rule_reason": "Coverage criteria apply",
                "supporting_policy": "GLP-1 Prior Authorization Policy",
            },
            {
                "medication": "Ozempic",
                "plan_id": "Plan_Silver",
                "coverage_status": "Covered",
                "tier": "Tier 3",
                "prior_authorization": "Yes",
                "step_therapy": "Yes",
                "quantity_limit": "4 pens per 28 days",
                "covered_alternatives": "",
                "rule_reason": "",
                "supporting_policy": "GLP-1 Prior Authorization Policy",
            },
            {
                "medication": "Wegovy",
                "plan_id": "Plan_Gold",
                "coverage_status": "Not Covered",
                "tier": "Excluded",
                "prior_authorization": "No",
                "step_therapy": "No",
                "quantity_limit": "None",
                "covered_alternatives": "Metformin",
                "rule_reason": "Weight management exclusion",
                "supporting_policy": "Weight Management Medication Policy",
            },
        ]
    )


def test_returns_exact_plan_specific_coverage_fields(
    formulary: pd.DataFrame,
) -> None:
    result = lookup_formulary(formulary, "  OZEMPIC!!! ", "Plan_Gold")

    assert tuple(result) == FORMULARY_RESULT_COLUMNS
    assert result == {
        "coverage_status": "Covered",
        "tier": "Tier 2",
        "prior_authorization": "Yes",
        "step_therapy": "Yes",
        "quantity_limit": "4 pens per 28 days",
        "covered_alternatives": "Metformin",
        "rule_reason": "Coverage criteria apply",
        "supporting_policy": "GLP-1 Prior Authorization Policy",
    }


def test_preserves_missing_source_values_without_inference(
    formulary: pd.DataFrame,
) -> None:
    result = lookup_formulary(formulary, "Ozempic", "Plan_Silver")

    assert result["covered_alternatives"] == ""
    assert result["rule_reason"] == ""


@pytest.mark.parametrize("medication", ["Ozempik", "Ozem", "semaglutide"])
def test_distinguishes_medication_not_found(
    formulary: pd.DataFrame,
    medication: str,
) -> None:
    with pytest.raises(MedicationNotFoundError, match=r"Medication not found"):
        lookup_formulary(formulary, medication, "Plan_Gold")


def test_configured_medication_absent_from_formulary_is_not_found(
    formulary: pd.DataFrame,
) -> None:
    with pytest.raises(MedicationNotFoundError, match=r"Victoza"):
        lookup_formulary(formulary, "Victoza", "Plan_Gold")


def test_distinguishes_medication_unavailable_for_selected_plan(
    formulary: pd.DataFrame,
) -> None:
    with pytest.raises(
        MedicationUnavailableForPlanError,
        match=r"Wegovy.*unavailable.*Plan_Silver",
    ):
        lookup_formulary(formulary, "Wegovy", "Plan_Silver")


def test_plan_matching_is_exact(formulary: pd.DataFrame) -> None:
    with pytest.raises(MedicationUnavailableForPlanError):
        lookup_formulary(formulary, "Ozempic", "plan_gold")

    with pytest.raises(MedicationUnavailableForPlanError):
        lookup_formulary(formulary, "Ozempic", "Plan_Gold ")


def test_duplicate_exact_rows_are_ambiguous(formulary: pd.DataFrame) -> None:
    duplicated = pd.concat([formulary, formulary.iloc[[0]]], ignore_index=True)

    with pytest.raises(AmbiguousFormularyMatchError, match=r"Multiple formulary"):
        lookup_formulary(duplicated, "Ozempic", "Plan_Gold")


def test_reports_missing_lookup_columns() -> None:
    incomplete = pd.DataFrame(
        {"medication": ["Ozempic"], "plan_id": ["Plan_Gold"]}
    )

    with pytest.raises(
        ValueError,
        match=r"Formulary data is missing required lookup columns",
    ):
        lookup_formulary(incomplete, "Ozempic", "Plan_Gold")


def test_requires_non_empty_plan_id(formulary: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match=r"plan_id must be a non-empty string"):
        lookup_formulary(formulary, "Ozempic", "")
