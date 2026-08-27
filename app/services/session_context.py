"""In-memory context for deterministic follow-up responses."""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.models import CoverageResult


class NoPreviousResponseError(LookupError):
    """Raised when a follow-up is requested before an initial response."""


@dataclass(frozen=True)
class SessionTurn:
    """One in-memory question and its validated deterministic response."""

    question: str
    response: CoverageResult
    created_at: datetime


@dataclass
class SessionContextService:
    """Retain validated results only for the active application session."""

    previous_questions: list[str] = field(default_factory=list)
    history: list[SessionTurn] = field(default_factory=list)
    last_response: CoverageResult | None = None

    def remember(self, question: str, response: CoverageResult) -> None:
        """Store a completed deterministic result for subsequent follow-ups."""
        if not question.strip():
            raise ValueError("question must be a non-empty string")
        normalized_question = question.strip()
        stored_response = response.model_copy(deep=True)
        self.previous_questions.append(normalized_question)
        self.history.append(
            SessionTurn(
                question=normalized_question,
                response=stored_response,
                created_at=datetime.now(timezone.utc),
            )
        )
        self.last_response = stored_response.model_copy(deep=True)

    def simplify_previous_response(self, question: str) -> CoverageResult:
        """Return a simpler presentation while preserving the prior evidence."""
        if self.last_response is None:
            raise NoPreviousResponseError(
                "A previous coverage response is required for this follow-up"
            )
        if not question.strip():
            raise ValueError("question must be a non-empty string")

        previous = self.last_response
        formulary = previous.evidence_package.formulary_evidence

        if previous.escalation is not None:
            explanation = (
                "More help is needed because: "
                f"{previous.escalation.unresolved_issue}"
            )
        elif formulary is not None:
            explanation = (
                f"{formulary.medication} is {formulary.coverage_status} "
                f"under plan {formulary.plan_id}."
            )
            if formulary.rule_reason:
                explanation += f" Reason: {formulary.rule_reason}"
        else:
            explanation = previous.plain_language_explanation

        simplified = previous.model_copy(
            deep=True,
            update={"plain_language_explanation": explanation},
        )
        self.remember(question, simplified)
        return self.last_response.model_copy(deep=True)

    def clear(self) -> None:
        """Remove all active-session conversation context."""
        self.previous_questions.clear()
        self.history.clear()
        self.last_response = None
