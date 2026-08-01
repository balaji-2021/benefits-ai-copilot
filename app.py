"""Minimal Streamlit interface for deterministic medication coverage results."""

from pathlib import Path

import streamlit as st

from app.retrieval.csv_loader import load_project_csv
from app.retrieval.member_lookup import NoActivePlanError, lookup_member_active_plans
from app.services.confidence import score_confidence
from app.services.escalation import evaluate_escalation
from app.services.evidence_builder import build_evidence_package
from app.services.response_builder import build_coverage_response
from app.services.session_context import SessionContextService
from app.validation.data_validation import validate_required_columns

DATA_DIR = Path("data")
POLICY_DIR = Path("policy_documents")
BENEFIT_SUMMARY_DIR = Path("benefit_summaries")


def _available(value: str | None) -> str:
    return value if value else "Not available"


def _load_members() -> tuple[list[str], object]:
    profiles = load_project_csv("member_profiles.csv", DATA_DIR)
    validate_required_columns(profiles, "member_profiles.csv")
    names = sorted(
        {
            str(name).strip()
            for name in profiles["member_name"]
            if str(name).strip()
        },
        key=str.casefold,
    )
    return names, profiles


def _active_plan_options(profiles: object, member_name: str) -> list[tuple[str, str]]:
    try:
        plans = lookup_member_active_plans(profiles, member_name)
    except NoActivePlanError:
        return []
    return [
        (str(row.plan_id), f"{row.plan_name} ({row.plan_id})")
        for row in plans.itertuples(index=False)
    ]


def _display_result(result: object) -> None:
    evidence = result.evidence_package
    member = evidence.member_context
    plan = evidence.plan_context
    formulary = evidence.formulary_evidence

    st.subheader("Result")
    st.write(f"Member: {member.member_name if member else 'Unresolved'}")
    if plan is not None:
        st.write(f"Plan: {plan.plan_name} ({plan.plan_id})")
    else:
        st.write("Plan: Unresolved")

    st.write(f"Coverage status: {result.coverage_status or 'Unable to determine'}")
    tier = formulary.tier if formulary else None
    prior_authorization = formulary.prior_authorization if formulary else None
    step_therapy = formulary.step_therapy if formulary else None
    quantity_limit = formulary.quantity_limit if formulary else None
    alternatives = formulary.covered_alternatives if formulary else None
    st.write(f"Tier: {_available(tier)}")
    st.write(f"Prior authorization: {_available(prior_authorization)}")
    st.write(f"Step therapy: {_available(step_therapy)}")
    st.write(f"Quantity limit: {_available(quantity_limit)}")
    st.write(f"Alternatives: {_available(alternatives)}")

    st.write("Explanation")
    st.write(result.plain_language_explanation)

    st.write("Evidence")
    if result.supporting_evidence:
        for source in result.supporting_evidence:
            st.write(f"- {source}")
    else:
        st.write("No supporting evidence was retrieved.")

    st.write(f"Confidence: {result.confidence.score}/100")
    if result.confidence.awarded_components:
        st.write(
            "Awarded components: "
            + ", ".join(result.confidence.awarded_components)
        )

    st.write("Next steps")
    for step in result.recommended_next_steps:
        st.write(f"- {step}")

    if result.escalation is not None:
        st.warning("This request requires escalation.")
        st.write("Escalation reasons")
        for reason in result.escalation.reasons:
            st.write(f"- {reason}")
        st.write(f"Unresolved issue: {result.escalation.unresolved_issue}")
        st.write(
            "Recommended support destination: "
            f"{result.escalation.recommended_support_destination.value}"
        )


st.title("Benefits & Coverage Advisor")

if "coverage_session" not in st.session_state:
    st.session_state.coverage_session = SessionContextService()

coverage_session = st.session_state.coverage_session

try:
    member_names, member_profiles = _load_members()
except Exception:
    st.error("Member data could not be loaded. Check the project data files.")
    st.stop()

if not member_names:
    st.error("No members are available in the project data.")
    st.stop()

selected_member = st.selectbox("Member", member_names)
plan_options = _active_plan_options(member_profiles, selected_member)
selected_plan_id: str | None = None

if len(plan_options) > 1:
    plan_labels = {label: plan_id for plan_id, label in plan_options}
    selected_plan_label = st.selectbox("Plan", list(plan_labels))
    selected_plan_id = plan_labels[selected_plan_label]
elif len(plan_options) == 1:
    selected_plan_id = plan_options[0][0]
    st.write(f"Plan: {plan_options[0][1]}")
else:
    st.warning("The selected member has no active plan.")

medication_name = st.text_input("Medication")

if st.button("Ask", type="primary"):
    if not medication_name.strip():
        st.warning("Enter a medication name.")
    else:
        try:
            evidence = build_evidence_package(
                selected_member,
                medication_name,
                selected_plan_id,
                data_dir=DATA_DIR,
                policy_dir=POLICY_DIR,
                benefit_summary_dir=BENEFIT_SUMMARY_DIR,
            )
            confidence = score_confidence(evidence)
            escalation = evaluate_escalation(
                member_question=f"Is {medication_name} covered?",
                detected_intent="coverage_lookup",
                evidence=evidence,
                confidence=confidence,
            )
            response = build_coverage_response(evidence, confidence, escalation)
            coverage_session.remember(
                f"Is {medication_name} covered?",
                response,
            )
        except Exception:
            st.error(
                "The request could not be completed. Check the selected member, "
                "plan, medication, and project data."
            )

if coverage_session.last_response is not None:
    if st.button("Explain more simply"):
        try:
            coverage_session.simplify_previous_response(
                "Can you explain that more simply?"
            )
        except Exception:
            st.error("The previous response could not be simplified.")
    _display_result(coverage_session.last_response)
