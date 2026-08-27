"""Exact plan-specific lookup for explicitly configured medication classes."""

from pathlib import Path

from app.models import FormularyEvidence, MedicationClassEvidence
from app.retrieval.csv_loader import load_project_csv
from app.validation.data_validation import validate_required_columns

MEDICATION_CLASSES = {
    "GLP-1": ("Ozempic", "Victoza", "Wegovy"),
}


def lookup_medication_class_coverage(
    medication_class: str,
    plan_id: str,
    *,
    data_dir: str | Path = "data",
) -> MedicationClassEvidence:
    """Return only exact configured class members present for the selected plan."""
    configured = MEDICATION_CLASSES.get(medication_class)
    if configured is None:
        raise ValueError(f"Unsupported medication class '{medication_class}'")

    formulary = load_project_csv("formulary.csv", data_dir)
    validate_required_columns(formulary, "formulary.csv")
    rows = formulary.loc[
        (formulary["plan_id"] == plan_id)
        & (formulary["medication"].isin(configured))
    ]
    by_medication = {str(row["medication"]): row for _, row in rows.iterrows()}
    entries = []
    for medication in configured:
        row = by_medication.get(medication)
        if row is None:
            continue
        entries.append(
            FormularyEvidence(
                medication=medication,
                plan_id=plan_id,
                coverage_status=str(row["coverage_status"]),
                tier=str(row["tier"]) or None,
                prior_authorization=str(row["prior_authorization"]) or None,
                step_therapy=str(row["step_therapy"]) or None,
                quantity_limit=str(row["quantity_limit"]) or None,
                covered_alternatives=str(row["covered_alternatives"]) or None,
                rule_reason=str(row["rule_reason"]) or None,
                supporting_policy=str(row["supporting_policy"]) or None,
            )
        )
    if not entries:
        raise LookupError(
            f"No configured {medication_class} medications found for plan '{plan_id}'"
        )
    return MedicationClassEvidence(
        medication_class=medication_class,
        plan_id=plan_id,
        formulary_entries=entries,
    )
