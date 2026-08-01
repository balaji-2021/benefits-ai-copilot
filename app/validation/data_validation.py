"""Column validation for project data files."""

from pathlib import Path

import pandas as pd


REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "member_profiles.csv": (
        "member_name",
        "plan_id",
        "plan_name",
        "age_range",
        "diagnoses",
        "prior_medications",
        "active_plan",
    ),
    "health_plans.csv": (
        "plan_id",
        "plan_name",
        "plan_type",
        "pharmacy_benefit_design",
        "formulary_name",
        "effective_date",
        "status",
    ),
    "formulary.csv": (
        "medication",
        "plan_id",
        "coverage_status",
        "tier",
        "prior_authorization",
        "step_therapy",
        "quantity_limit",
        "covered_alternatives",
        "rule_reason",
        "supporting_policy",
    ),
    "medication_reference.csv": (
        "medication",
        "indication",
        "plain_language",
        "common_side_effects",
    ),
    "eval_cases.csv": (
        "case_id",
        "category",
        "member_question",
        "expected_intent",
        "expected_coverage_status",
        "expected_escalation",
        "expected_trigger_detected",
        "confidence_applicable",
        "expected_confidence",
        "expected_sources",
        "confidence_rationale",
        "pass_criteria",
    ),
}


class DataValidationError(ValueError):
    """Raised when project data does not match its required schema."""


def validate_required_columns(
    dataframe: pd.DataFrame,
    file_name: str | Path,
) -> None:
    """Validate that a DataFrame contains every required column for a file.

    The function only inspects column labels. It does not add, rename, remove,
    or otherwise modify columns or values in the input DataFrame.
    """
    name = Path(file_name).name

    try:
        required = REQUIRED_COLUMNS[name]
    except KeyError as exc:
        supported = ", ".join(sorted(REQUIRED_COLUMNS))
        raise DataValidationError(
            f"No required-column schema is defined for '{name}'. "
            f"Supported files: {supported}"
        ) from exc

    present = set(dataframe.columns)
    missing = [column for column in required if column not in present]

    if missing:
        missing_columns = ", ".join(missing)
        raise DataValidationError(
            f"File '{name}' is missing required columns: {missing_columns}"
        )
