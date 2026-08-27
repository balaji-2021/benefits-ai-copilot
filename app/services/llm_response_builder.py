"""Optional LLM composition with deterministic validation and fallback."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.llm.client import OpenAIClient, OpenAIClientError
from app.models import (
    ConfidenceResult,
    CoverageResult,
    EscalationResult,
    EvidencePackage,
)
from app.services.response_builder import build_coverage_response

DEFAULT_PROMPT_PATH = Path(__file__).parents[1] / "prompts" / "coverage_response.md"
_UNSAFE_PHRASES = re.compile(
    r"\b(?:i|we|your plan)\s+(?:approve|deny|prescribe|recommend)\b|"
    r"\byou should\s+(?:take|stop|increase|decrease)\b",
    re.IGNORECASE,
)
_PLAN_ID = re.compile(r"\bPlan_[A-Za-z0-9_-]+\b")


class _CompositionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coverage_status: str | None
    confidence_score: int = Field(ge=0, le=100)
    confidence_decision: Literal["respond", "escalate"]
    escalation_required: bool
    explanation: str = Field(min_length=1, max_length=4000)
    citations: list[str]


@dataclass(frozen=True)
class LLMCompositionResult:
    """Validated response plus whether optional LLM composition was accepted."""

    response: CoverageResult
    used_llm: bool
    fallback_reason: str | None = None


def _render_prompt(
    template: str,
    user_question: str,
    evidence: EvidencePackage,
    confidence: ConfidenceResult,
    escalation: EscalationResult | None,
    citations: list[str],
) -> str:
    rendered = template.replace(
        "{{EVIDENCE_PACKAGE}}",
        evidence.model_dump_json(indent=2),
    ).replace(
        "{{CONFIDENCE_RESULT}}",
        confidence.model_dump_json(indent=2),
    ).replace(
        "{{ESCALATION_RESULT}}",
        escalation.model_dump_json(indent=2) if escalation else "null",
    )
    contract = {
        "coverage_status": "Copy the deterministic coverage status exactly",
        "confidence_score": "Copy the deterministic score exactly",
        "confidence_decision": "Copy respond or escalate exactly",
        "escalation_required": "True only when Escalation Result is present",
        "explanation": "Plain-language composition using supplied evidence only",
        "citations": citations,
    }
    return (
        f"{rendered}\n\n"
        "## User Question\n\n"
        f"{json.dumps(user_question)}\n\n"
        "## Machine-readable output contract\n\n"
        "Return one raw JSON object with exactly these fields and no Markdown. "
        "Copy all locked values exactly. The citations array must exactly match "
        "the supplied array.\n\n"
        f"{json.dumps(contract, indent=2)}"
    )


def _validate_composition(
    raw_output: str,
    deterministic: CoverageResult,
) -> str:
    parsed = _CompositionOutput.model_validate_json(raw_output)
    expected_escalation = deterministic.escalation is not None

    if parsed.coverage_status != deterministic.coverage_status:
        raise ValueError("LLM changed the deterministic coverage status")
    if parsed.confidence_score != deterministic.confidence.score:
        raise ValueError("LLM changed the deterministic confidence score")
    if parsed.confidence_decision != deterministic.confidence.decision:
        raise ValueError("LLM changed the deterministic confidence decision")
    if parsed.escalation_required is not expected_escalation:
        raise ValueError("LLM changed the deterministic escalation decision")
    if parsed.citations != deterministic.supporting_evidence:
        raise ValueError("LLM citations differ from approved evidence citations")
    if _UNSAFE_PHRASES.search(parsed.explanation):
        raise ValueError("LLM output contains prohibited decision or advice language")

    resolved_plan = deterministic.evidence_package.plan_context
    allowed_plan_id = resolved_plan.plan_id if resolved_plan else None
    mentioned_plan_ids = set(_PLAN_ID.findall(parsed.explanation))
    if mentioned_plan_ids.difference({allowed_plan_id} if allowed_plan_id else set()):
        raise ValueError("LLM output introduced a different plan context")

    return parsed.explanation.strip()


def build_llm_coverage_response(
    user_question: str,
    evidence: EvidencePackage,
    confidence: ConfidenceResult,
    escalation: EscalationResult | None,
    client: OpenAIClient,
    *,
    detected_intent: str = "coverage_lookup",
    deterministic_response: CoverageResult | None = None,
    prompt_path: str | Path = DEFAULT_PROMPT_PATH,
) -> LLMCompositionResult:
    """Compose an explanation or return the authoritative deterministic result."""
    deterministic = deterministic_response or build_coverage_response(
        evidence, confidence, escalation, detected_intent=detected_intent
    )
    try:
        template = Path(prompt_path).read_text(encoding="utf-8")
        prompt = _render_prompt(
            template,
            user_question,
            evidence,
            confidence,
            escalation,
            deterministic.supporting_evidence,
        )
        raw_output = client.create_response(prompt)
        explanation = _validate_composition(raw_output, deterministic)
    except OpenAIClientError:
        return LLMCompositionResult(
            response=deterministic,
            used_llm=False,
            fallback_reason="llm_request_failed",
        )
    except (OSError, ValidationError, ValueError, json.JSONDecodeError):
        return LLMCompositionResult(
            response=deterministic,
            used_llm=False,
            fallback_reason="llm_output_invalid",
        )

    composed = deterministic.model_copy(
        deep=True,
        update={"plain_language_explanation": explanation},
    )
    return LLMCompositionResult(response=composed, used_llm=True)
