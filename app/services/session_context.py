"""In-memory context for deterministic follow-up responses."""

from dataclasses import dataclass, field

from app.models import CoverageResult


class NoPreviousResponseError(LookupError):
    """Raised when a follow-up is requested before an initial response."""


@dataclass
class SessionContextService:
    """Retain validated results only for the active application session."""

    previous_questions: list[str] = field(default_factory=list)
    last_response: CoverageResult | None = None

    def remember(self, question: str, response: CoverageResult) -> None:
        """Store a completed deterministic result for subsequent follow-ups."""
        if not question.strip():
            raise ValueError("question must be a non-empty string")
        self.previous_questions.append(question)
        self.last_response = response.model_copy(deep=True)

    def simplify_previous_response(self, question: str) -> CoverageResult:
        """Return a simpler presentation while preserving the prior evidence."""
        if self.last_response is None:
            raise NoPreviousResponseError(
                "A previous coverage response is required for this follow-up"
            )
        if not question.strip():
            raise ValueError("question must be a non-empty string")

        self.previous_questions.append(question)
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
        self.last_response = simplified
        return simplified.model_copy(deep=True)
