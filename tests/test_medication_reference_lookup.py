"""Tests for medication education lookup."""

import pandas as pd
import pytest

from app.retrieval.medication_reference_lookup import (
    MEDICATION_EDUCATION_COLUMNS,
    AmbiguousMedicationReferenceError,
    MedicationReferenceNotFoundError,
    lookup_medication_reference,
)


@pytest.fixture
def medication_reference() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "medication": "Ozempic",
                "indication": "Type 2 Diabetes",
                "plain_language": "Stored plain-language explanation.",
                "common_side_effects": "Nausea,Diarrhea",
            },
            {
                "medication": "Metformin",
                "indication": "Type 2 Diabetes",
                "plain_language": "",
                "common_side_effects": "",
            },
        ]
    )


def test_returns_only_stored_medication_education(
    medication_reference: pd.DataFrame,
) -> None:
    result = lookup_medication_reference(
        medication_reference,
        "  OZEMPIC!!! ",
    )

    assert tuple(result) == MEDICATION_EDUCATION_COLUMNS
    assert result == {
        "indication": "Type 2 Diabetes",
        "plain_language": "Stored plain-language explanation.",
        "common_side_effects": "Nausea,Diarrhea",
    }
    assert "coverage_status" not in result
    assert "recommendation" not in result


def test_supports_only_configured_normalization_aliases(
    medication_reference: pd.DataFrame,
) -> None:
    result = lookup_medication_reference(
        medication_reference,
        "metformin hydrochloride",
    )

    assert result["indication"] == "Type 2 Diabetes"


def test_preserves_missing_source_information_without_generation(
    medication_reference: pd.DataFrame,
) -> None:
    result = lookup_medication_reference(
        medication_reference,
        "Metformin",
    )

    assert result["plain_language"] == ""
    assert result["common_side_effects"] == ""


@pytest.mark.parametrize(
    "medication",
    ["Ozempik", "Ozem", "semaglutide", "diabetes medicine", None],
)
def test_unresolved_medication_has_no_generated_education(
    medication_reference: pd.DataFrame,
    medication: object,
) -> None:
    with pytest.raises(
        MedicationReferenceNotFoundError,
        match=r"Medication reference not found",
    ):
        lookup_medication_reference(medication_reference, medication)


def test_configured_medication_absent_from_reference_is_not_found(
    medication_reference: pd.DataFrame,
) -> None:
    with pytest.raises(MedicationReferenceNotFoundError, match=r"Victoza"):
        lookup_medication_reference(medication_reference, "Victoza")


def test_duplicate_reference_rows_are_ambiguous(
    medication_reference: pd.DataFrame,
) -> None:
    duplicated = pd.concat(
        [medication_reference, medication_reference.iloc[[0]]],
        ignore_index=True,
    )

    with pytest.raises(
        AmbiguousMedicationReferenceError,
        match=r"Multiple medication reference rows",
    ):
        lookup_medication_reference(duplicated, "Ozempic")


def test_reports_missing_reference_columns() -> None:
    incomplete = pd.DataFrame({"medication": ["Ozempic"]})

    with pytest.raises(
        ValueError,
        match=r"Medication reference data is missing required columns",
    ):
        lookup_medication_reference(incomplete, "Ozempic")
