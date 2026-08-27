"""Streamlit interface for deterministic medication coverage results."""

from pathlib import Path

import streamlit as st

from app.agents.orchestrator import AgentTrace, run_agentic_workflow
from app.llm.factory import create_session_client
from app.retrieval.csv_loader import load_project_csv
from app.retrieval.member_lookup import NoActivePlanError, lookup_member_active_plans
from app.services.feedback import save_prototype_feedback
from app.services.question_parser import (
    AmbiguousMedicationQuestionError,
    MedicationQuestionNotResolvedError,
)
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

    if result.escalation is not None:
        destination = result.escalation.recommended_support_destination.value
        st.warning(
            f"This needs human review. Contact **{destination}**."
        )

    member_name = member.member_name if member else "Unresolved"
    plan_name = plan.plan_name if plan else "Unresolved"
    st.caption(f"{member_name} · {plan_name}")

    is_plan_answer = result.detected_intent.startswith("plan_")
    if is_plan_answer:
        st.markdown(f"**Plan answer** &nbsp;&nbsp;·&nbsp;&nbsp; **Confidence:** {result.confidence.score}%")
    else:
        coverage_status = result.coverage_status or "Unable to determine"
        st.markdown(
            f"**Coverage:** {coverage_status} &nbsp;&nbsp;·&nbsp;&nbsp; "
            f"**Confidence:** {result.confidence.score}%"
        )

    st.write(result.plain_language_explanation)

    if not is_plan_answer:
        restrictions = [
            ("Tier", tier),
            ("Prior authorization", prior_authorization),
            ("Step therapy", step_therapy),
            ("Quantity limit", quantity_limit),
        ]
        for label, value in restrictions:
            st.markdown(f"**{label}:** {_available(value)}")

    if alternatives and alternatives.casefold() != "none":
        st.markdown(f"**Covered alternatives:** {alternatives}")
        if result.detected_intent in {"alternatives", "medical_advice"}:
            st.caption(
                "Ask a healthcare professional whether an alternative is appropriate."
            )

    if result.recommended_next_steps:
        st.markdown("**Next step:** " + result.recommended_next_steps[0])

    with st.expander("Evidence and details"):
        if result.supporting_evidence:
            for source in result.supporting_evidence:
                st.write(f"- {source}")
        else:
            st.write("No supporting evidence was retrieved.")
        st.caption(_confidence_label(result.confidence.meets_threshold))
        if len(result.recommended_next_steps) > 1:
            st.write("**Additional next steps**")
            for step in result.recommended_next_steps[1:]:
                st.write(f"- {step}")
        if result.escalation is not None:
            st.write(f"**Unresolved issue:** {result.escalation.unresolved_issue}")


def _display_feedback_form(question: str, result: object) -> None:
    with st.expander("Share prototype feedback"):
        st.caption("Do not include health details, passwords, or API keys.")
        with st.form("prototype_feedback", clear_on_submit=True):
            satisfaction = st.select_slider(
                "Satisfaction",
                options=[1, 2, 3, 4, 5],
                value=3,
                format_func=lambda score: f"{score} / 5",
            )
            comment = st.text_area(
                "Optional comment",
                placeholder="What could be clearer?",
                max_chars=1000,
            )
            submitted = st.form_submit_button("Submit feedback")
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


def _display_agent_trace(traces: list[AgentTrace], used_llm: bool) -> None:
    with st.expander("Specialized agent workflow"):
        mode = "LLM-grounded composition" if used_llm else "deterministic fallback"
        st.caption(f"Response mode: {mode}")
        for trace in traces:
            status = "Completed" if trace.status == "completed" else "Fallback"
            st.write(f"**{trace.role} — {status}**")
            st.caption(trace.responsibility)
            if trace.evidence_sources:
                st.caption("Sources: " + ", ".join(trace.evidence_sources))


st.title("Benefits & Coverage Advisor")
st.caption(
    "Plan-specific medication coverage from synthetic prototype data. "
    "Not medical, legal, or coverage-decision advice."
)

with st.sidebar:
    st.header("Session settings")
    provider_label = st.selectbox(
        "Response provider",
        ["Deterministic only", "OpenAI", "Claude"],
        help="The provider may compose wording but cannot change coverage rules.",
    )
    provider = {
        "OpenAI": "openai",
        "Claude": "claude",
    }.get(provider_label)
    if st.session_state.get("session_key_provider") != provider:
        st.session_state.pop("session_api_key", None)
        st.session_state.session_key_provider = provider
    default_model = (
        "gpt-5.6-terra" if provider == "openai" else "claude-sonnet-4-20250514"
    )
    session_model = ""
    if provider is not None:
        session_model = st.text_input(
            "Model",
            value=default_model,
            key=f"session_model_{provider}",
        )
        st.text_input(
            f"{provider_label} API key",
            type="password",
            key="session_api_key",
            autocomplete="off",
            help=(
                "Held in memory for this browser session only. It is not written "
                "to project files, feedback, or logs."
            ),
        )
    if st.session_state.get("session_api_key"):
        if provider is not None:
            st.success("A session-only API key is available.")
        else:
            st.warning("A session key is still in memory but is not being used.")
        if st.button("Clear API key"):
            del st.session_state["session_api_key"]
            st.rerun()
    else:
        st.caption("No API key is required for deterministic coverage answers.")
    st.caption("The key is sent only to the selected provider for this session.")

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
            session_client = None
            session_key = st.session_state.get("session_api_key", "")
            if provider is not None and session_key:
                session_client = create_session_client(
                    provider,
                    session_key,
                    session_model,
                )
            workflow = run_agentic_workflow(
                selected_member,
                user_question,
                selected_plan_id,
                context_medication=context_medication,
                client=session_client,
                data_dir=DATA_DIR,
                policy_dir=POLICY_DIR,
                benefit_summary_dir=BENEFIT_SUMMARY_DIR,
            )
            coverage_session.remember(
                workflow.parsed_question.question,
                workflow.response,
            )
            st.session_state.latest_agent_traces = workflow.traces
            st.session_state.latest_used_llm = workflow.used_llm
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

    st.subheader("Your answers")
    for turn in reversed(coverage_session.history):
        with st.chat_message("user"):
            st.write(turn.question)
        with st.chat_message("assistant"):
            _display_result(turn.response)

    latest_turn = coverage_session.history[-1]
    _display_feedback_form(latest_turn.question, latest_turn.response)

    if st.session_state.get("latest_agent_traces"):
        with st.sidebar:
            _display_agent_trace(
                st.session_state.latest_agent_traces,
                st.session_state.get("latest_used_llm", False),
            )
