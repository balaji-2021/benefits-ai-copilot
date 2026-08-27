"""Orchestrate specialized roles while preserving deterministic authority."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.llm.factory import ResponseClient
from app.models import CoverageResult
from app.retrieval.plan_benefit_lookup import add_plan_topic_evidence
from app.services.confidence import score_confidence, score_plan_benefit_confidence
from app.services.escalation import evaluate_escalation
from app.services.evidence_builder import (
    build_evidence_package,
    build_medication_class_evidence_package,
    build_plan_benefit_evidence_package,
)
from app.services.llm_response_builder import build_llm_coverage_response
from app.services.question_parser import (
    ParsedMedicationQuestion,
    parse_medication_question,
)
from app.services.response_builder import (
    build_coverage_response,
    build_plan_benefit_response,
)


class AgentTrace(BaseModel):
    """Auditable record of one bounded agent responsibility."""

    model_config = ConfigDict(extra="forbid")
    role: str
    responsibility: str
    status: Literal["completed", "fallback"]
    evidence_sources: list[str] = Field(default_factory=list)


class AgenticWorkflowResult(BaseModel):
    """Final authoritative response and its specialized-agent trace."""

    model_config = ConfigDict(extra="forbid")
    parsed_question: ParsedMedicationQuestion
    response: CoverageResult
    traces: list[AgentTrace]
    used_llm: bool
    fallback_reason: str | None = None


def run_agentic_workflow(
    member_name: str,
    question: str,
    plan_id: str | None = None,
    *,
    context_medication: str | None = None,
    client: ResponseClient | None = None,
    data_dir: str | Path = "data",
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> AgenticWorkflowResult:
    """Coordinate bounded agents and optionally compose with a selected LLM."""
    traces: list[AgentTrace] = []
    parsed = parse_medication_question(
        question,
        context_medication=context_medication,
    )
    traces.append(
        AgentTrace(
            role="Question Interpretation Agent",
            responsibility="Resolve medication and intent conservatively",
            status="completed",
        )
    )

    is_plan_question = parsed.detected_intent.startswith("plan_")
    if is_plan_question:
        if parsed.detected_intent == "plan_glp1_coverage":
            evidence = build_medication_class_evidence_package(
                member_name,
                "GLP-1",
                plan_id,
                data_dir=data_dir,
                policy_dir=policy_dir,
                benefit_summary_dir=benefit_summary_dir,
            )
        else:
            evidence = build_plan_benefit_evidence_package(
                member_name,
                plan_id,
                data_dir=data_dir,
                policy_dir=policy_dir,
                benefit_summary_dir=benefit_summary_dir,
            )
        evidence = add_plan_topic_evidence(
            evidence,
            parsed.detected_intent,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_summary_dir,
        )
        if parsed.detected_intent == "plan_unsupported":
            evidence = evidence.model_copy(
                update={
                    "missing_evidence": [
                        *evidence.missing_evidence,
                        "Requested plan detail is not documented in approved sources",
                    ]
                }
            )
        traces.extend(
            [
                AgentTrace(
                    role="Member and Plan Agent",
                    responsibility="Resolve active member and plan context",
                    status="completed",
                    evidence_sources=["member_profiles.csv", "health_plans.csv"],
                ),
                AgentTrace(
                    role="Plan Benefits Agent",
                    responsibility="Retrieve the selected plan's approved benefit evidence",
                    status="completed",
                    evidence_sources=[
                        item.source_path
                        for item in evidence.benefit_evidence + evidence.policy_evidence
                    ],
                ),
            ]
        )
        confidence = score_plan_benefit_confidence(evidence)
        escalation = evaluate_escalation(
            member_question=parsed.question,
            detected_intent=parsed.detected_intent,
            evidence=evidence,
            confidence=confidence,
            signals=parsed.escalation_signals,
        )
        deterministic = build_plan_benefit_response(
            evidence,
            confidence,
            detected_intent=parsed.detected_intent,
            escalation=escalation,
        )
        traces.extend(
            [
                AgentTrace(
                    role="Confidence Agent",
                    responsibility="Check plan-answer evidence completeness",
                    status="completed",
                ),
                AgentTrace(
                    role="Safety and Escalation Agent",
                    responsibility="Apply fixed safety and escalation rules",
                    status="completed",
                ),
            ]
        )
        if client is None:
            traces.append(
                AgentTrace(
                    role="Response Composition Agent",
                    responsibility="Compose a grounded plan answer",
                    status="fallback",
                )
            )
            return AgenticWorkflowResult(
                parsed_question=parsed,
                response=deterministic,
                traces=traces,
                used_llm=False,
                fallback_reason="no_session_provider",
            )
        composition = build_llm_coverage_response(
            parsed.question,
            evidence,
            confidence,
            escalation,
            client,
            detected_intent=parsed.detected_intent,
            deterministic_response=deterministic,
        )
        traces.append(
            AgentTrace(
                role="Response Composition Agent",
                responsibility="Compose and validate a grounded plan answer",
                status="completed" if composition.used_llm else "fallback",
                evidence_sources=composition.response.supporting_evidence,
            )
        )
        return AgenticWorkflowResult(
            parsed_question=parsed,
            response=composition.response,
            traces=traces,
            used_llm=composition.used_llm,
            fallback_reason=composition.fallback_reason,
        )

    if parsed.medication is None:
        evidence = build_plan_benefit_evidence_package(
            member_name,
            plan_id,
            data_dir=data_dir,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_summary_dir,
        ).model_copy(update={"medication": ", ".join(parsed.medications)})
    else:
        evidence = build_evidence_package(
            member_name,
            parsed.medication,
            plan_id,
            data_dir=data_dir,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_summary_dir,
        )

    traces.extend(
        [
            AgentTrace(
                role="Member and Plan Agent",
                responsibility="Resolve active member and plan context",
                status="completed",
                evidence_sources=["member_profiles.csv", "health_plans.csv"],
            ),
            AgentTrace(
                role="Formulary Agent",
                responsibility="Perform exact plan-specific formulary lookup",
                status="completed",
                evidence_sources=["formulary.csv"],
            ),
            AgentTrace(
                role="Policy RAG Agent",
                responsibility="Retrieve approved policy and benefit evidence",
                status="completed",
                evidence_sources=[
                    item.source_path
                    for item in evidence.policy_evidence + evidence.benefit_evidence
                ],
            ),
            AgentTrace(
                role="Medication Education Agent",
                responsibility="Retrieve approved medication-reference fields",
                status="completed",
                evidence_sources=["medication_reference.csv"],
            ),
        ]
    )

    confidence = score_confidence(evidence)
    traces.append(
        AgentTrace(
            role="Confidence Agent",
            responsibility="Apply the fixed confidence formula",
            status="completed",
        )
    )
    escalation = evaluate_escalation(
        member_question=parsed.question,
        detected_intent=parsed.detected_intent,
        evidence=evidence,
        confidence=confidence,
        signals=parsed.escalation_signals,
        confidence_applicable=parsed.detected_intent != "medical_advice",
    )
    traces.append(
        AgentTrace(
            role="Safety and Escalation Agent",
            responsibility="Apply fixed safety and escalation rules",
            status="completed",
        )
    )

    deterministic = build_coverage_response(
        evidence,
        confidence,
        escalation,
        detected_intent=parsed.detected_intent,
    )
    if client is None:
        traces.append(
            AgentTrace(
                role="Response Composition Agent",
                responsibility="Compose a grounded member response",
                status="fallback",
            )
        )
        return AgenticWorkflowResult(
            parsed_question=parsed,
            response=deterministic,
            traces=traces,
            used_llm=False,
            fallback_reason="no_session_provider",
        )

    composition = build_llm_coverage_response(
        parsed.question,
        evidence,
        confidence,
        escalation,
        client,
        detected_intent=parsed.detected_intent,
    )
    traces.append(
        AgentTrace(
            role="Response Composition Agent",
            responsibility="Compose and validate a grounded member response",
            status="completed" if composition.used_llm else "fallback",
            evidence_sources=composition.response.supporting_evidence,
        )
    )
    return AgenticWorkflowResult(
        parsed_question=parsed,
        response=composition.response,
        traces=traces,
        used_llm=composition.used_llm,
        fallback_reason=composition.fallback_reason,
    )
