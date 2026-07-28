"""Exact, plan-specific formulary lookup utilities."""

import pandas as pd

from app.retrieval.medication_normalizer import normalize_medication_name


FORMULARY_RESULT_COLUMNS = (
    "coverage_status",
    "tier",
    "prior_authorization",
    "step_therapy",
    "quantity_limit",
    "covered_alternatives",
    "rule_reason",
    "supporting_policy",
)
REQUIRED_FORMULARY_COLUMNS = frozenset(
    {"medication", "plan_id", *FORMULARY_RESULT_COLUMNS}
)


class FormularyLookupError(LookupError):
    """Base exception for formulary lookup failures."""


class MedicationNotFoundError(FormularyLookupError):
    """Raised when a medication is unsupported or absent from the formulary."""


class MedicationUnavailableForPlanError(FormularyLookupError):
    """Raised when a medication exists but has no row for the selected plan."""


class AmbiguousFormularyMatchError(FormularyLookupError):
    """Raised when duplicate rows prevent one exact formulary result."""


def lookup_formulary(
    formulary: pd.DataFrame,
    medication: object,
    plan_id: str,
) -> dict[str, object]:
    """Return the exact formulary row fields for a medication and plan.

    Medication input is resolved only through configured normalization aliases.
    Plan IDs must match literally. No missing values or coverage rules are
    inferred.
    """
    missing_columns = sorted(
        REQUIRED_FORMULARY_COLUMNS.difference(formulary.columns)
    )
    if missing_columns:
        missing = ", ".join(missing_columns)
        raise ValueError(
            f"Formulary data is missing required lookup columns: {missing}"
        )

    if not isinstance(plan_id, str) or not plan_id:
        raise ValueError("plan_id must be a non-empty string")

    normalized_medication = normalize_medication_name(medication)
    if normalized_medication is None:
        raise MedicationNotFoundError(f"Medication not found: {medication}")

    medication_matches = formulary.loc[
        formulary["medication"] == normalized_medication
    ]
    if medication_matches.empty:
        raise MedicationNotFoundError(
            f"Medication not found: {normalized_medication}"
        )

    plan_matches = medication_matches.loc[
        medication_matches["plan_id"] == plan_id
    ]
    if plan_matches.empty:
        raise MedicationUnavailableForPlanError(
            f"Medication '{normalized_medication}' was found but is unavailable "
            f"for plan '{plan_id}'"
        )

    if len(plan_matches) > 1:
        raise AmbiguousFormularyMatchError(
            f"Multiple formulary rows found for medication "
            f"'{normalized_medication}' and plan '{plan_id}'"
        )

    return plan_matches.iloc[0].loc[list(FORMULARY_RESULT_COLUMNS)].to_dict()
