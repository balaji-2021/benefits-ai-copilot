"""Tests for deterministic evidence package assembly."""

from pathlib import Path

import pandas as pd

from app.services.evidence_builder import (
    build_evidence_package,
    build_plan_benefit_evidence_package,
)


def _write_project_data(data_dir: Path, *, multiple_plans: bool = False) -> None:
    member_rows = [
        "M-0001,Alex Smith,Plan_Gold,Gold PPO Synthetic Plan,45 - 54,"
        "Type 2 Diabetes,Metformin,TRUE"
    ]
    if multiple_plans:
        member_rows.append(
            "M-0001,Alex Smith,Plan_Silver,Silver HMO Synthetic Plan,45 - 54,"
            "Type 2 Diabetes,Metformin,TRUE"
        )
    (data_dir / "member_profiles.csv").write_text(
        "member_id,member_name,plan_id,plan_name,age_range,diagnoses,"
        "prior_medications,active_plan\n"
        + "\n".join(member_rows)
        + "\n",
        encoding="utf-8",
    )
    (data_dir / "health_plans.csv").write_text(
        "plan_id,plan_name,plan_type,pharmacy_benefit_design,formulary_name,"
        "effective_date,status\n"
        "Plan_Gold,Gold PPO Synthetic Plan,PPO,Expanded pharmacy benefit,"
        "Gold Formulary,2026-01-01,Active\n"
        "Plan_Silver,Silver HMO Synthetic Plan,HMO,Integrated pharmacy benefit,"
        "Silver Formulary,2026-01-01,Active\n",
        encoding="utf-8",
    )
    (data_dir / "formulary.csv").write_text(
        "medication,plan_id,coverage_status,tier,prior_authorization,"
        "step_therapy,quantity_limit,covered_alternatives,rule_reason,"
        "supporting_policy\n"
        "Ozempic,Plan_Gold,Covered,Tier 2,Yes,Yes,4 pens per 28 days,"
        "Metformin,Criteria apply,PA-001 | GLP-1 Prior Authorization Policy\n",
        encoding="utf-8",
    )
    (data_dir / "medication_reference.csv").write_text(
        "medication,indication,plain_language,common_side_effects\n"
        "Ozempic,Type 2 Diabetes,Stored explanation,Nausea\n",
        encoding="utf-8",
    )


def _project_directories(tmp_path: Path) -> tuple[Path, Path, Path]:
    data_dir = tmp_path / "data"
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    data_dir.mkdir()
    policy_dir.mkdir()
    benefit_dir.mkdir()
    return data_dir, policy_dir, benefit_dir


def test_builds_complete_package_from_deterministic_sources(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir)
    policy_file = policy_dir / "GLP-1 Prior Authorization Policy.txt"
    policy_file.write_text("Stored policy evidence.", encoding="utf-8")

    package = build_evidence_package(
        "alex smith",
        " ozempic. ",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.member_context is not None
    assert package.member_context.member_name == "Alex Smith"
    assert package.plan_context is not None
    assert package.plan_context.plan_id == "Plan_Gold"
    assert package.formulary_evidence is not None
    assert package.formulary_evidence.coverage_status == "Covered"
    assert package.medication_evidence is not None
    assert package.medication_evidence.indication == "Type 2 Diabetes"
    assert len(package.policy_evidence) == 1
    assert package.policy_evidence[0].content_text == "Stored policy evidence."
    assert package.missing_evidence == []
    assert package.evidence_conflicts == []

    expected_sources = {
        *(str((data_dir / name).resolve()) for name in (
            "member_profiles.csv",
            "health_plans.csv",
            "formulary.csv",
            "medication_reference.csv",
        )),
        str(policy_file.resolve()),
    }
    assert set(package.evidence_sources) == expected_sources


def test_optional_plan_selection_resolves_multiple_active_plans(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir, multiple_plans=True)
    (policy_dir / "GLP-1 Prior Authorization Policy.md").write_text(
        "Policy",
        encoding="utf-8",
    )

    package = build_evidence_package(
        "Alex Smith",
        "Ozempic",
        "Plan_Gold",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.member_context is not None
    assert package.member_context.plan_id == "Plan_Gold"
    assert package.evidence_conflicts == []


def test_builds_plan_benefit_evidence_from_matching_approved_summary(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir)
    summary = benefit_dir / "Gold_PPO_Synthetic_Plan_Benefit_Summary.txt"
    summary.write_text(
        "Pharmacy benefits are included.",
        encoding="utf-8",
    )

    package = build_plan_benefit_evidence_package(
        "Alex Smith",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.medication == "Not applicable"
    assert package.member_context is not None
    assert package.plan_context is not None
    assert package.formulary_evidence is None
    assert package.policy_evidence == []
    assert len(package.benefit_evidence) == 1
    assert package.benefit_evidence[0].document_category == "benefit_summary"
    assert package.benefit_evidence[0].content_text == (
        "Pharmacy benefits are included."
    )
    assert str(summary.resolve()) in package.evidence_sources
    assert package.missing_evidence == []
    assert package.evidence_conflicts == []


def test_ambiguous_active_plans_are_reported_without_guessing(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir, multiple_plans=True)

    package = build_evidence_package(
        "Alex Smith",
        "Ozempic",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.member_context is None
    assert package.plan_context is None
    assert package.formulary_evidence is None
    assert package.evidence_conflicts == [
        "Multiple active member plans require an explicit plan selection"
    ]
    assert "Selected member plan" in package.missing_evidence


def test_missing_member_and_unsupported_medication_are_indicators(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir)

    package = build_evidence_package(
        "Unknown Member",
        "Ozempik",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.member_context is None
    assert package.plan_context is None
    assert package.formulary_evidence is None
    assert package.medication_evidence is None
    assert any("Unknown Member" in item for item in package.missing_evidence)
    assert any("Ozempik" in item for item in package.missing_evidence)


def test_missing_policy_document_is_reported(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir)

    package = build_evidence_package(
        "Alex Smith",
        "Ozempic",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.formulary_evidence is not None
    assert package.policy_evidence == []
    assert package.missing_evidence == [
        "Policy document 'GLP-1 Prior Authorization Policy'"
    ]


def test_ambiguous_medication_reference_is_reported_as_conflict(
    tmp_path: Path,
) -> None:
    data_dir, policy_dir, benefit_dir = _project_directories(tmp_path)
    _write_project_data(data_dir)
    reference_path = data_dir / "medication_reference.csv"
    reference = pd.read_csv(reference_path, dtype=str)
    reference = pd.concat([reference, reference.iloc[[0]]], ignore_index=True)
    reference.to_csv(reference_path, index=False)

    package = build_evidence_package(
        "Alex Smith",
        "Ozempic",
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert package.medication_evidence is None
    assert any(
        "multiple medication reference rows" in item.lower()
        for item in package.evidence_conflicts
    )
