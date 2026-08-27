"""Tests for exact configured medication-class coverage lookup."""

from app.retrieval.medication_class_lookup import lookup_medication_class_coverage


def test_glp1_lookup_returns_only_selected_plan_entries() -> None:
    evidence = lookup_medication_class_coverage("GLP-1", "Plan_Silver")

    assert evidence.plan_id == "Plan_Silver"
    assert [entry.medication for entry in evidence.formulary_entries] == [
        "Ozempic",
        "Victoza",
        "Wegovy",
    ]
    assert all(entry.plan_id == "Plan_Silver" for entry in evidence.formulary_entries)
    assert evidence.formulary_entries[0].tier == "Tier 3"
