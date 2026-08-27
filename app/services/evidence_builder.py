"""Deterministic assembly of approved evidence into an EvidencePackage."""

from pathlib import Path

import pandas as pd

from app.models import (
    EvidencePackage,
    FormularyEvidence,
    MedicationEvidence,
    MemberContext,
    PlanContext,
    PolicyEvidence,
)
from app.retrieval.csv_loader import load_project_csv
from app.retrieval.document_loader import (
    SUPPORTED_DOCUMENT_EXTENSIONS,
    DocumentLoadError,
    load_document,
)
from app.retrieval.formulary_lookup import (
    AmbiguousFormularyMatchError,
    MedicationNotFoundError,
    MedicationUnavailableForPlanError,
    lookup_formulary,
)
from app.retrieval.medication_normalizer import normalize_medication_name
from app.retrieval.medication_reference_lookup import (
    AmbiguousMedicationReferenceError,
    MedicationReferenceNotFoundError,
    lookup_medication_reference,
)
from app.retrieval.member_lookup import (
    MemberNotFoundError,
    NoActivePlanError,
    lookup_member_active_plans,
)
from app.retrieval.medication_class_lookup import lookup_medication_class_coverage
from app.validation.data_validation import validate_required_columns


def _optional_text(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value)
    return text if text else None


def _append_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _select_member_plan(
    active_plans: pd.DataFrame,
    plan_id: str | None,
    missing: list[str],
    conflicts: list[str],
) -> pd.Series | None:
    if plan_id is None:
        if len(active_plans) != 1:
            conflicts.append(
                "Multiple active member plans require an explicit plan selection"
            )
            missing.append("Selected member plan")
            return None
        return active_plans.iloc[0]

    matches = active_plans.loc[active_plans["plan_id"] == plan_id]
    if matches.empty:
        missing.append(f"Active member plan '{plan_id}'")
        return None
    if len(matches) > 1:
        conflicts.append(f"Multiple active member rows found for plan '{plan_id}'")
        return None
    return matches.iloc[0]


def _build_plan_context(
    plans: pd.DataFrame,
    selected_member: pd.Series,
    missing: list[str],
    conflicts: list[str],
) -> PlanContext | None:
    plan_id = str(selected_member["plan_id"])
    matches = plans.loc[plans["plan_id"] == plan_id]
    if matches.empty:
        missing.append(f"Health plan '{plan_id}'")
        return None
    if len(matches) > 1:
        conflicts.append(f"Multiple health plan rows found for plan '{plan_id}'")
        return None

    row = matches.iloc[0]
    if str(row["plan_name"]) != str(selected_member["plan_name"]):
        conflicts.append(
            f"Member and health plan names conflict for plan '{plan_id}'"
        )

    return PlanContext(
        plan_id=plan_id,
        plan_name=str(row["plan_name"]),
        plan_type=str(row["plan_type"]),
        pharmacy_benefit_design=str(row["pharmacy_benefit_design"]),
        formulary_name=str(row["formulary_name"]),
        effective_date=str(row["effective_date"]),
        status=str(row["status"]),
    )


def _load_applicable_policy(
    supporting_policy: str | None,
    policy_dir: Path,
    benefit_summary_dir: Path,
    sources: list[str],
    missing: list[str],
    conflicts: list[str],
) -> list[PolicyEvidence]:
    if not supporting_policy:
        missing.append("Supporting policy reference")
        return []

    policy_title = supporting_policy.rsplit("|", maxsplit=1)[-1].strip()
    matches = [
        path
        for path in sorted(policy_dir.rglob("*"))
        if path.is_file()
        and path.suffix.casefold() in SUPPORTED_DOCUMENT_EXTENSIONS
        and path.stem.casefold() == policy_title.casefold()
    ]
    if not matches:
        missing.append(f"Policy document '{policy_title}'")
        return []
    if len(matches) > 1:
        conflicts.append(f"Multiple policy documents match '{policy_title}'")
        return []

    try:
        records = load_document(
            matches[0],
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_summary_dir,
        )
    except DocumentLoadError as exc:
        missing.append(f"Unreadable policy document '{policy_title}': {exc}")
        return []

    _append_unique(sources, str(matches[0].resolve()))
    return [PolicyEvidence(**record) for record in records]


def _load_plan_benefit_summary(
    plan_context: PlanContext,
    policy_dir: Path,
    benefit_summary_dir: Path,
    sources: list[str],
    missing: list[str],
    conflicts: list[str],
) -> list[PolicyEvidence]:
    expected_stem = (
        plan_context.plan_name.replace(" ", "_") + "_Benefit_Summary"
    ).casefold()
    matches = [
        path
        for path in sorted(benefit_summary_dir.rglob("*"))
        if path.is_file()
        and path.suffix.casefold() in SUPPORTED_DOCUMENT_EXTENSIONS
        and path.stem.casefold() == expected_stem
    ]
    if not matches:
        missing.append(f"Benefit summary for plan '{plan_context.plan_id}'")
        return []
    if len(matches) > 1:
        conflicts.append(
            f"Multiple benefit summaries match plan '{plan_context.plan_id}'"
        )
        return []

    try:
        records = load_document(
            matches[0],
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_summary_dir,
        )
    except DocumentLoadError as exc:
        missing.append(
            f"Unreadable benefit summary for plan '{plan_context.plan_id}': {exc}"
        )
        return []

    _append_unique(sources, str(matches[0].resolve()))
    return [PolicyEvidence(**record) for record in records]


def build_plan_benefit_evidence_package(
    member_name: str,
    plan_id: str | None = None,
    *,
    data_dir: str | Path = "data",
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> EvidencePackage:
    """Build plan and benefit-summary evidence without medication retrieval."""
    data_path = Path(data_dir)
    policy_path = Path(policy_dir)
    benefit_path = Path(benefit_summary_dir)
    profiles = load_project_csv("member_profiles.csv", data_path)
    plans = load_project_csv("health_plans.csv", data_path)
    validate_required_columns(profiles, "member_profiles.csv")
    validate_required_columns(plans, "health_plans.csv")

    sources = [
        str((data_path / "member_profiles.csv").resolve()),
        str((data_path / "health_plans.csv").resolve()),
    ]
    missing: list[str] = []
    conflicts: list[str] = []
    member_context: MemberContext | None = None
    plan_context: PlanContext | None = None
    try:
        active_plans = lookup_member_active_plans(profiles, member_name)
        selected_member = _select_member_plan(
            active_plans,
            plan_id,
            missing,
            conflicts,
        )
    except MemberNotFoundError:
        missing.append(f"Member '{member_name}'")
        selected_member = None
    except NoActivePlanError:
        missing.append(f"Active plan for member '{member_name}'")
        selected_member = None

    if selected_member is not None:
        member_context = MemberContext(
            member_id=str(selected_member["member_id"]),
            member_name=str(selected_member["member_name"]),
            plan_id=str(selected_member["plan_id"]),
            plan_name=str(selected_member["plan_name"]),
            active_plan=selected_member["active_plan"],
            age_range=_optional_text(selected_member["age_range"]),
            diagnoses=_optional_text(selected_member["diagnoses"]),
            prior_medications=_optional_text(selected_member["prior_medications"]),
        )
        plan_context = _build_plan_context(
            plans,
            selected_member,
            missing,
            conflicts,
        )

    benefit_evidence = (
        _load_plan_benefit_summary(
            plan_context,
            policy_path,
            benefit_path,
            sources,
            missing,
            conflicts,
        )
        if plan_context is not None
        else []
    )
    return EvidencePackage(
        medication="Not applicable",
        member_context=member_context,
        plan_context=plan_context,
        benefit_evidence=benefit_evidence,
        evidence_sources=sources,
        missing_evidence=missing,
        evidence_conflicts=conflicts,
    )


def build_medication_class_evidence_package(
    member_name: str,
    medication_class: str,
    plan_id: str | None = None,
    *,
    data_dir: str | Path = "data",
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> EvidencePackage:
    """Build selected-plan evidence for an explicitly configured medication class."""
    evidence = build_plan_benefit_evidence_package(
        member_name,
        plan_id,
        data_dir=data_dir,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_summary_dir,
    )
    if evidence.plan_context is None:
        return evidence.model_copy(update={"medication": medication_class})
    try:
        class_evidence = lookup_medication_class_coverage(
            medication_class,
            evidence.plan_context.plan_id,
            data_dir=data_dir,
        )
    except (LookupError, ValueError) as exc:
        return evidence.model_copy(
            update={
                "medication": medication_class,
                "missing_evidence": [*evidence.missing_evidence, str(exc)],
            }
        )
    source = str((Path(data_dir) / "formulary.csv").resolve())
    return evidence.model_copy(
        update={
            "medication": medication_class,
            "medication_class_evidence": class_evidence,
            "evidence_sources": list(
                dict.fromkeys([*evidence.evidence_sources, source])
            ),
        }
    )


def build_evidence_package(
    member_name: str,
    medication_name: str,
    plan_id: str | None = None,
    *,
    data_dir: str | Path = "data",
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> EvidencePackage:
    """Build a source-preserving evidence package without inference or an LLM."""
    data_path = Path(data_dir)
    policy_path = Path(policy_dir)
    benefit_path = Path(benefit_summary_dir)
    file_names = (
        "member_profiles.csv",
        "health_plans.csv",
        "formulary.csv",
        "medication_reference.csv",
    )
    frames = {
        file_name: load_project_csv(file_name, data_path)
        for file_name in file_names
    }
    for file_name, frame in frames.items():
        validate_required_columns(frame, file_name)

    sources = [str((data_path / file_name).resolve()) for file_name in file_names]
    missing: list[str] = []
    conflicts: list[str] = []
    normalized_medication = normalize_medication_name(medication_name)
    package_medication = normalized_medication or medication_name

    member_context: MemberContext | None = None
    plan_context: PlanContext | None = None
    selected_member: pd.Series | None = None
    try:
        active_plans = lookup_member_active_plans(
            frames["member_profiles.csv"],
            member_name,
        )
        selected_member = _select_member_plan(
            active_plans,
            plan_id,
            missing,
            conflicts,
        )
    except MemberNotFoundError:
        missing.append(f"Member '{member_name}'")
    except NoActivePlanError:
        missing.append(f"Active plan for member '{member_name}'")

    if selected_member is not None:
        member_context = MemberContext(
            member_id=str(selected_member["member_id"]),
            member_name=str(selected_member["member_name"]),
            plan_id=str(selected_member["plan_id"]),
            plan_name=str(selected_member["plan_name"]),
            active_plan=selected_member["active_plan"],
            age_range=_optional_text(selected_member["age_range"]),
            diagnoses=_optional_text(selected_member["diagnoses"]),
            prior_medications=_optional_text(selected_member["prior_medications"]),
        )
        plan_context = _build_plan_context(
            frames["health_plans.csv"],
            selected_member,
            missing,
            conflicts,
        )

    medication_evidence: MedicationEvidence | None = None
    try:
        reference = lookup_medication_reference(
            frames["medication_reference.csv"],
            medication_name,
        )
        medication_evidence = MedicationEvidence(
            medication=package_medication,
            **reference,
        )
    except MedicationReferenceNotFoundError as exc:
        missing.append(str(exc))
    except AmbiguousMedicationReferenceError as exc:
        conflicts.append(str(exc))

    formulary_evidence: FormularyEvidence | None = None
    policy_evidence: list[PolicyEvidence] = []
    if normalized_medication is None:
        missing.append(f"Normalized medication '{medication_name}'")
    elif plan_context is None:
        missing.append("Plan-specific formulary evidence")
    else:
        try:
            formulary_result = lookup_formulary(
                frames["formulary.csv"],
                normalized_medication,
                plan_context.plan_id,
            )
            formulary_evidence = FormularyEvidence(
                medication=normalized_medication,
                plan_id=plan_context.plan_id,
                **formulary_result,
            )
            policy_evidence = _load_applicable_policy(
                formulary_evidence.supporting_policy,
                policy_path,
                benefit_path,
                sources,
                missing,
                conflicts,
            )
        except (MedicationNotFoundError, MedicationUnavailableForPlanError) as exc:
            missing.append(str(exc))
        except AmbiguousFormularyMatchError as exc:
            conflicts.append(str(exc))

    return EvidencePackage(
        medication=package_medication,
        member_context=member_context,
        plan_context=plan_context,
        formulary_evidence=formulary_evidence,
        policy_evidence=policy_evidence,
        medication_evidence=medication_evidence,
        evidence_sources=sources,
        missing_evidence=missing,
        evidence_conflicts=conflicts,
    )
