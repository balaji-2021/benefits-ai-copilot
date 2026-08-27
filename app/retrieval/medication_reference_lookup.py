"""Medication education lookup from the project reference data."""

import pandas as pd

from app.retrieval.medication_normalizer import normalize_medication_name


MEDICATION_EDUCATION_COLUMNS = (
    "indication",
    "plain_language",
    "common_side_effects",
)
REQUIRED_REFERENCE_COLUMNS = frozenset(
    {"medication", *MEDICATION_EDUCATION_COLUMNS}
)


class MedicationReferenceLookupError(LookupError):
    """Base exception for medication reference lookup failures."""


class MedicationReferenceNotFoundError(MedicationReferenceLookupError):
    """Raised when medication education is unavailable in reference data."""


class AmbiguousMedicationReferenceError(MedicationReferenceLookupError):
    """Raised when duplicate rows prevent one exact education result."""


def lookup_medication_reference(
    medication_reference: pd.DataFrame,
    medication: object,
) -> dict[str, object]:
    """Return only stored education fields for an exact normalized medication.

    This function does not inspect coverage data, make coverage decisions, add
    medical advice, or generate values that are absent from the source row.
    """
    missing_columns = sorted(
        REQUIRED_REFERENCE_COLUMNS.difference(medication_reference.columns)
    )
    if missing_columns:
        missing = ", ".join(missing_columns)
        raise ValueError(
            f"Medication reference data is missing required columns: {missing}"
        )

    normalized_medication = normalize_medication_name(medication)
    if normalized_medication is None:
        raise MedicationReferenceNotFoundError(
            f"Medication reference not found: {medication}"
        )

    matches = medication_reference.loc[
        medication_reference["medication"] == normalized_medication
    ]
    if matches.empty:
        raise MedicationReferenceNotFoundError(
            f"Medication reference not found: {normalized_medication}"
        )

    if len(matches) > 1:
        raise AmbiguousMedicationReferenceError(
            f"Multiple medication reference rows found for "
            f"'{normalized_medication}'"
        )

    return matches.iloc[0].loc[list(MEDICATION_EDUCATION_COLUMNS)].to_dict()
