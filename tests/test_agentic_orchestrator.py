"""Integration tests for the guardrailed specialized-agent workflow."""

from pathlib import Path

from app.agents.orchestrator import run_agentic_workflow


def test_workflow_coordinates_specialized_roles_without_llm() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "Is Ozempic covered?",
        "Plan_Gold",
    )

    assert result.response.coverage_status == "Covered"
    assert result.response.confidence.score == 100
    assert result.used_llm is False
    assert result.fallback_reason == "no_session_provider"
    assert [trace.role for trace in result.traces] == [
        "Question Interpretation Agent",
        "Member and Plan Agent",
        "Formulary Agent",
        "Policy RAG Agent",
        "Medication Education Agent",
        "Confidence Agent",
        "Safety and Escalation Agent",
        "Response Composition Agent",
    ]
    assert result.traces[-1].status == "fallback"


def test_policy_agent_trace_preserves_approved_sources() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "Does Ozempic require prior authorization?",
        "Plan_Gold",
    )

    policy_trace = next(
        trace for trace in result.traces if trace.role == "Policy RAG Agent"
    )
    assert policy_trace.evidence_sources
    assert all(
        {"policy_documents", "benefit_summaries"}.intersection(Path(source).parts)
        for source in policy_trace.evidence_sources
    )


def test_plan_benefits_agent_answers_from_selected_plan_summary() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "Does my plan include pharmacy benefits?",
        "Plan_Gold",
    )

    assert result.response.detected_intent == "plan_pharmacy_benefits"
    assert result.response.coverage_status is None
    assert "includes outpatient prescription drug coverage" in (
        result.response.plain_language_explanation
    )
    assert result.response.confidence.score == 100
    assert result.response.escalation is None
    assert any(trace.role == "Plan Benefits Agent" for trace in result.traces)
    assert all(
        "Gold_PPO_Synthetic_Plan_Benefit_Summary.pdf" in source
        for source in result.response.supporting_evidence
        if "benefit_summaries" in source
    )


def test_plan_pharmacy_coverage_synonym_uses_plan_benefits_workflow() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "Does my plan include pharmacy coverage?",
        "Plan_Gold",
    )

    assert result.response.detected_intent == "plan_pharmacy_benefits"
    assert "includes outpatient prescription drug coverage" in (
        result.response.plain_language_explanation
    )
    assert result.response.confidence.score == 100
    assert result.response.escalation is None


def test_plan_process_question_retrieves_cited_policy() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "What is an expedited review?",
        "Plan_Gold",
    )

    assert "72 hours" in result.response.plain_language_explanation
    assert any(
        "appeals_and_exceptions_guide.md" in source
        for source in result.response.supporting_evidence
    )


def test_undocumented_plan_detail_escalates_without_guessing() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "What is my prescription copay?",
        "Plan_Gold",
    )

    assert result.response.escalation is not None
    assert result.response.confidence.score == 70
    assert "could not fully answer" in result.response.plain_language_explanation


def test_glp1_class_question_summarizes_exact_plan_formulary_entries() -> None:
    result = run_agentic_workflow(
        "Declan Rice",
        "Is GLP-1 covered under my plan?",
        "Plan_Gold",
    )

    explanation = result.response.plain_language_explanation
    assert "varies by medication" in explanation
    assert "Ozempic: Covered" in explanation
    assert "Victoza: Covered" in explanation
    assert "Wegovy: Not Covered" in explanation
    assert "prior authorization required" in explanation
    assert result.response.escalation is None
    assert any(
        source.endswith("formulary.csv")
        for source in result.response.supporting_evidence
    )
