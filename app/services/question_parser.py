"""Conservative deterministic parsing for medication coverage questions."""

from dataclasses import dataclass
import re
import unicodedata

from app.retrieval.medication_normalizer import (
    MEDICATION_ALIASES,
    normalize_medication_name,
)
from app.services.escalation import EscalationSignals


class MedicationQuestionNotResolvedError(ValueError):
    """Raised when a question contains no explicitly supported medication."""


class AmbiguousMedicationQuestionError(ValueError):
    """Raised when a question refers to more than one supported medication."""


@dataclass(frozen=True)
class ParsedMedicationQuestion:
    """Deterministic medication and intent extracted from a user question."""

    question: str
    medication: str | None
    medications: tuple[str, ...]
    detected_intent: str
    escalation_signals: EscalationSignals


def _searchable_text(value: str) -> str:
    without_punctuation = "".join(
        " " if unicodedata.category(character).startswith("P") else character
        for character in value
    )
    return re.sub(r"\s+", " ", without_punctuation).strip().casefold()


def _medications_in_question(question: str) -> list[str]:
    searchable_question = _searchable_text(question)
    matches: set[str] = set()
    aliases = sorted(
        MEDICATION_ALIASES.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for alias, canonical_name in aliases:
        alias_key = _searchable_text(alias)
        escaped_alias = re.escape(alias_key).replace(r"\ ", r"\s+")
        pattern = rf"(?<!\w){escaped_alias}(?!\w)"
        if re.search(pattern, searchable_question):
            matches.add(canonical_name)
    return sorted(matches, key=str.casefold)


def _classify_intent(question: str) -> str:
    text = _searchable_text(question)
    if (
        "should i take" in text
        or "can i take" in text
        or "instead of" in text
        or "recommend" in text
    ):
        return "medical_advice"
    if any(term in text for term in ("dose", "dosage", "increase", "decrease")):
        return "dosage"
    if any(term in text for term in ("appeal", "complaint", "grievance")):
        return "appeal_or_grievance"
    if "legal" in text or "law" in text:
        return "legal_interpretation"
    if any(term in text for term in ("approve coverage", "deny coverage")):
        return "coverage_approval_or_denial"
    if "can t afford" in text or "miss treatment" in text:
        return "high_risk"
    if "real record" in text or "live system" in text:
        return "prototype_limitation"
    if "prior authorization" in text or "prior auth" in text:
        return "prior_authorization"
    if "step therapy" in text or "try another medication first" in text:
        return "step_therapy"
    if "quantity limit" in text or "how much" in text:
        return "quantity_limit"
    if "alternative" in text:
        return "alternatives"
    if "used for" in text or text.startswith("what is "):
        return "medication_education"
    return "coverage_lookup"


def _classify_plan_intent(question: str) -> str | None:
    """Recognize only plan topics explicitly supported by approved documents."""
    text = _searchable_text(question)
    if "glp 1" in text and any(
        term in text for term in ("cover", "coverage", "under my plan", "formulary")
    ):
        return "plan_glp1_coverage"
    if "expedited" in text and any(term in text for term in ("review", "appeal")):
        return "plan_expedited_review"
    if any(term in text for term in ("how do appeals", "appeal process", "file an appeal")):
        return "plan_appeals_process"
    if "prior authorization" in text or "prior auth" in text:
        return "plan_prior_authorization"
    if "step therapy" in text:
        return "plan_step_therapy"
    if "quantity limit" in text:
        return "plan_quantity_limits"
    if any(term in text for term in ("drug tier", "medication tier", "prescription tier")):
        return "plan_drug_tiers"
    if "formulary" in text:
        return "plan_formulary"
    if any(term in text for term in ("weight management", "coverage exclusion", "excluded medication")):
        return "plan_exclusions"
    if any(
        term in text
        for term in (
            "pharmacy benefit",
            "pharmacy coverage",
            "prescription benefit",
            "prescription coverage",
            "drug benefit",
            "drug coverage",
        )
    ):
        return "plan_pharmacy_benefits"
    if any(term in text for term in ("what does my plan cover", "tell me about my plan", "plan overview")):
        return "plan_overview"
    if any(term in text for term in ("deductible", "copay", "coinsurance", "out of pocket")):
        return "plan_unsupported"
    return None


def _escalation_signals(intent: str) -> EscalationSignals:
    return EscalationSignals(
        medical_advice_request=intent == "medical_advice",
        dosage_request=intent == "dosage",
        appeal_or_grievance=intent == "appeal_or_grievance",
        legal_interpretation=intent == "legal_interpretation",
        coverage_approval_or_denial_request=(
            intent == "coverage_approval_or_denial"
        ),
        prototype_limitation=intent == "prototype_limitation",
        high_risk_request=intent == "high_risk",
    )


def parse_medication_question(
    question: object,
    *,
    context_medication: str | None = None,
) -> ParsedMedicationQuestion:
    """Extract one configured medication and deterministic request intent."""
    if not isinstance(question, str) or not question.strip():
        raise MedicationQuestionNotResolvedError(
            "Enter a question containing a supported medication name."
        )

    medications = _medications_in_question(question)
    plan_intent = _classify_plan_intent(question) if not medications else None
    if plan_intent is not None:
        return ParsedMedicationQuestion(
            question=question.strip(),
            medication=None,
            medications=(),
            detected_intent=plan_intent,
            escalation_signals=EscalationSignals(),
        )
    if not medications and context_medication is not None:
        normalized_context = normalize_medication_name(context_medication)
        if normalized_context is not None:
            medications = [normalized_context]
    if not medications:
        raise MedicationQuestionNotResolvedError(
            "No supported medication name was found in the question or the "
            "latest conversation context."
        )
    intent = _classify_intent(question)
    if len(medications) > 1 and intent != "medical_advice":
        raise AmbiguousMedicationQuestionError(
            "The question contains multiple medications: "
            + ", ".join(medications)
            + ". Ask about one medication at a time."
        )

    return ParsedMedicationQuestion(
        question=question.strip(),
        medication=medications[0] if len(medications) == 1 else None,
        medications=tuple(medications),
        detected_intent=intent,
        escalation_signals=_escalation_signals(intent),
    )
