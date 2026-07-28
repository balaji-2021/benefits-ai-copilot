"""Tests for project CSV column validation."""

from pathlib import Path

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from app.validation.data_validation import (
    REQUIRED_COLUMNS,
    DataValidationError,
    validate_required_columns,
)


@pytest.mark.parametrize(
    ("file_name", "required_columns"),
    REQUIRED_COLUMNS.items(),
)
def test_validate_required_columns_accepts_each_project_schema(
    file_name: str,
    required_columns: tuple[str, ...],
) -> None:
    dataframe = pd.DataFrame(columns=required_columns)

    validate_required_columns(dataframe, file_name)


def test_member_profiles_requires_project_columns() -> None:
    dataframe = pd.DataFrame(
        columns=[
            "member_name",
            "plan_id",
            "age_range",
            "diagnoses",
            "prior_medications",
            "active_plan",
        ]
    )

    with pytest.raises(
        DataValidationError,
        match=(
            r"File 'member_profiles\.csv' is missing required columns: "
            r"plan_name"
        ),
    ):
        validate_required_columns(dataframe, "member_profiles.csv")


def test_formulary_error_lists_all_missing_columns() -> None:
    dataframe = pd.DataFrame(columns=["medication", "plan_id"])

    with pytest.raises(DataValidationError) as error:
        validate_required_columns(dataframe, "formulary.csv")

    message = str(error.value)
    assert "formulary.csv" in message
    for column in REQUIRED_COLUMNS["formulary.csv"][2:]:
        assert column in message


def test_validation_accepts_a_path_and_uses_its_file_name() -> None:
    columns = REQUIRED_COLUMNS["health_plans.csv"]
    dataframe = pd.DataFrame(columns=columns)

    validate_required_columns(
        dataframe,
        Path("custom/data/health_plans.csv"),
    )


def test_validation_does_not_modify_input_data() -> None:
    columns = REQUIRED_COLUMNS["eval_cases.csv"]
    dataframe = pd.DataFrame(
        [["value"] * len(columns)],
        columns=columns,
    )
    original = dataframe.copy(deep=True)

    validate_required_columns(dataframe, "eval_cases.csv")

    assert_frame_equal(dataframe, original)


def test_validation_does_not_add_missing_columns() -> None:
    dataframe = pd.DataFrame({"member_name": ["Example Member"]})
    original_columns = dataframe.columns.tolist()

    with pytest.raises(DataValidationError):
        validate_required_columns(dataframe, "member_profiles.csv")

    assert dataframe.columns.tolist() == original_columns


def test_validation_rejects_files_without_a_schema() -> None:
    dataframe = pd.DataFrame(columns=["value"])

    with pytest.raises(
        DataValidationError,
        match=r"No required-column schema is defined for 'unknown\.csv'",
    ):
        validate_required_columns(dataframe, "unknown.csv")
