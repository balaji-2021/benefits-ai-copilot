"""Streamlit interface for deterministic medication coverage results."""

from pathlib import Path

import streamlit as st

from app.retrieval.csv_loader import load_project_csv
from app.retrieval.member_lookup import NoActivePlanError, lookup_member_active_plans
from app.services.confidence import score_confidence
from app.services.escalation import evaluate_escalation
from app.services.evidence_builder import (
    build_evidence_package,
    build_plan_benefit_evidence_package,
)
from app.services.feedback import save_prototype_feedback
from app.services.question_parser import (
    AmbiguousMedicationQuestionError,
    MedicationQuestionNotResolvedError,
    parse_medication_question,
)
from app.services.response_builder import build_coverage_response
from app.services.session_context import SessionContextService
from app.validation.data_validation import validate_required_columns

DATA_DIR = Path("data")
POLICY_DIR = Path("policy_documents")
BENEFIT_SUMMARY_DIR = Path("benefit_summaries")
FEEDBACK_PATH = Path("logs/prototype_feedback.csv")


def _available(value: str | None) -> str:
    return value if value else "Not available"


def _confidence_label(meets_threshold: bool) -> str:
    if meets_threshold:
        return "Sufficient evidence"
    return "Human review required"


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
    tier = formulary.tier if formulary else None
    prior_authorization = formulary.prior_authorization if formulary else None
    step_therapy = formulary.step_therapy if formulary else None
    quantity_limit = formulary.quantity_limit if formulary else None
    alternatives = formulary.covered_alternatives if formulary else None

    st.divider()
    st.header("Coverage result")

    if result.escalation is not None:
        destination = result.escalation.recommended_support_destination.value
        st.warning(
            "Human support is recommended because this request could not be "
            f"fully resolved. Contact: **{destination}**."
        )

    member_name = member.member_name if member else "Unresolved"
    plan_name = f"{plan.plan_name} ({plan.plan_id})" if plan else "Unresolved"
    st.caption(f"Member: {member_name}  ·  Plan: {plan_name}")

    if result.detected_intent == "alternatives":
        st.subheader("Covered alternatives")
        st.write(_available(alternatives))
        st.caption(
            "Coverage does not establish whether an alternative is medically "
            "appropriate. Discuss treatment options with a healthcare professional."
        )

    status_column, confidence_column = st.columns(2)
    with status_column:
        st.subheader("Coverage status")
        st.metric(
            "Determination",
            result.coverage_status or "Unable to determine",
        )
    with confidence_column:
        st.subheader("Confidence")
        st.metric("Evidence score", f"{result.confidence.score}/100")
        st.progress(result.confidence.score)
        st.caption(_confidence_label(result.confidence.meets_threshold))

    st.subheader("Explanation")
    st.write(result.plain_language_explanation)

    st.subheader("Restrictions")
    restriction_columns = st.columns(4)
    restriction_columns[0].metric("Tier", _available(tier))
    restriction_columns[1].metric(
        "Prior authorization",
        _available(prior_authorization),
    )
    restriction_columns[2].metric("Step therapy", _available(step_therapy))
    restriction_columns[3].metric("Quantity limit", _available(quantity_limit))

    if result.detected_intent != "alternatives":
        st.subheader("Covered alternatives")
        st.write(_available(alternatives))

    with st.expander("Supporting evidence and confidence details"):
        if result.supporting_evidence:
            for source in result.supporting_evidence:
                st.write(f"- {source}")
        else:
            st.write("No supporting evidence was retrieved.")
        if result.confidence.awarded_components:
            st.write("**Confidence components awarded**")
            for component in result.confidence.awarded_components:
                st.write(f"- {component}")
        if result.confidence.missing_components:
            st.write("**Confidence components missing**")
            for component in result.confidence.missing_components:
                st.write(f"- {component}")

    st.subheader("Next steps")
    for step in result.recommended_next_steps:
        st.write(f"- {step}")

    if result.escalation is not None:
        with st.expander("Escalation details", expanded=True):
            st.write(f"**Unresolved issue:** {result.escalation.unresolved_issue}")
            st.write("**Reasons for escalation**")
            for reason in result.escalation.reasons:
                st.write(f"- {reason}")
            st.write(
                "**Recommended support destination:** "
                f"{result.escalation.recommended_support_destination.value}"
            )


def _display_feedback_form(question: str, result: object) -> None:
    st.divider()
    st.subheader("Prototype feedback")
    st.caption(
        "Help evaluate this prototype. Do not include names, health details, "
        "passwords, API keys, or other sensitive information in your comment."
    )
    with st.form("prototype_feedback", clear_on_submit=True):
        satisfaction = st.select_slider(
            "How satisfied are you with this result?",
            options=[1, 2, 3, 4, 5],
            value=3,
            format_func=lambda score: f"{score} / 5",
        )
        comment = st.text_area(
            "Optional comment",
            placeholder="Share feedback about clarity or usefulness.",
            max_chars=1000,
        )
        submitted = st.form_submit_button("Submit prototype feedback")
    if submitted:
        try:
            save_prototype_feedback(
                satisfaction_score=satisfaction,
                comment=comment,
                question=question,
                result=result.coverage_status or "Unable to determine",
                confidence=result.confidence.score,
                escalated=result.escalation is not None,
                output_path=FEEDBACK_PATH,
            )
            st.success("Prototype feedback saved locally. Thank you.")
        except Exception:
            st.error("Prototype feedback could not be saved locally.")


st.title("Benefits & Coverage Advisor")
st.write(
    "Review deterministic, plan-specific medication coverage information and "
    "the approved evidence used to support it."
)
st.info(
    "Prototype disclaimer: This demo uses synthetic project data and approved "
    "sample documents. It does not access live health-plan systems, make "
    "coverage decisions, or provide medical or legal advice."
)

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

with st.form("coverage_question", clear_on_submit=True):
    user_question = st.text_input(
        "Ask a coverage question",
        placeholder="For example: Is Ozempic covered?",
    )
    ask_submitted = st.form_submit_button("Ask", type="primary")

if ask_submitted:
    if not user_question.strip():
        st.warning("Enter a question containing a medication name.")
    else:
        try:
            context_medication = (
                coverage_session.last_response.evidence_package.medication
                if coverage_session.last_response is not None
                else None
            )
            parsed_question = parse_medication_question(
                user_question,
                context_medication=context_medication,
            )
            if parsed_question.medication is None:
                evidence = build_plan_benefit_evidence_package(
                    selected_member,
                    selected_plan_id,
                    data_dir=DATA_DIR,
                    policy_dir=POLICY_DIR,
                    benefit_summary_dir=BENEFIT_SUMMARY_DIR,
                ).model_copy(
                    update={"medication": ", ".join(parsed_question.medications)}
                )
            else:
                evidence = build_evidence_package(
                    selected_member,
                    parsed_question.medication,
                    selected_plan_id,
                    data_dir=DATA_DIR,
                    policy_dir=POLICY_DIR,
                    benefit_summary_dir=BENEFIT_SUMMARY_DIR,
                )
            confidence = score_confidence(evidence)
            escalation = evaluate_escalation(
                member_question=parsed_question.question,
                detected_intent=parsed_question.detected_intent,
                evidence=evidence,
                confidence=confidence,
                signals=parsed_question.escalation_signals,
                confidence_applicable=(
                    parsed_question.detected_intent != "medical_advice"
                ),
            )
            response = build_coverage_response(
                evidence,
                confidence,
                escalation,
                detected_intent=parsed_question.detected_intent,
            )
            coverage_session.remember(
                parsed_question.question,
                response,
            )
        except (
            MedicationQuestionNotResolvedError,
            AmbiguousMedicationQuestionError,
        ) as exc:
            st.warning(str(exc))
        except Exception:
            st.error(
                "The request could not be completed. Check the selected member, "
                "plan, question, and project data."
            )

if coverage_session.history:
    action_columns = st.columns(2)
    if action_columns[0].button("Explain latest answer more simply"):
        try:
            coverage_session.simplify_previous_response(
                "Can you explain that more simply?"
            )
        except Exception:
            st.error("The previous response could not be simplified.")
    if action_columns[1].button("Clear conversation"):
        coverage_session.clear()
        st.rerun()

    st.subheader("Conversation")
    st.caption("Most recent question first")
    for turn in reversed(coverage_session.history):
        with st.chat_message("user"):
            st.write(turn.question)
            st.caption(turn.created_at.strftime("%Y-%m-%d %H:%M UTC"))
        with st.chat_message("assistant"):
            _display_result(turn.response)

    latest_turn = coverage_session.history[-1]
    _display_feedback_form(latest_turn.question, latest_turn.response)
