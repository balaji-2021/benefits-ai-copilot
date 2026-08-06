"""Deterministic escalation evaluation and payload construction."""

from dataclasses import dataclass

from app.models import (
    ConfidenceResult,
    EscalationPriority,
    EscalationResult,
    EvidencePackage,
    SupportDestination,
)


@dataclass(frozen=True)
class EscalationSignals:
    """Explicit request-level signals supplied by deterministic intent handling."""

    unsupported_medication: bool = False
    ambiguous_medication: bool = False
    medical_advice_request: bool = False
    dosage_request: bool = False
    appeal_or_grievance: bool = False
    legal_interpretation: bool = False
    coverage_approval_or_denial_request: bool = False
    prototype_limitation: bool = False
    high_risk_request: bool = False


_DESTINATIONS = {
    EscalationPriority.HIGH_RISK: SupportDestination.HUMAN_SUPPORT_REPRESENTATIVE,
    EscalationPriority.MEDICAL_ADVICE: SupportDestination.HEALTHCARE_PROFESSIONAL,
    EscalationPriority.LEGAL_APPEAL_GRIEVANCE: SupportDestination.MEMBER_SERVICES,
    EscalationPriority.COVERAGE_APPROVAL_DENIAL: (
        SupportDestination.PHARMACY_BENEFITS_SUPPORT
    ),
    EscalationPriority.EVIDENCE_CONFLICT: SupportDestination.MEMBER_SERVICES,
    EscalationPriority.MISSING_EVIDENCE: SupportDestination.MEMBER_SERVICES,
    EscalationPriority.MISSING_MEMBER_CONTEXT: SupportDestination.MEMBER_SERVICES,
    EscalationPriority.UNSUPPORTED_MEDICATION: (
        SupportDestination.PHARMACY_BENEFITS_SUPPORT
    ),
    EscalationPriority.LOW_CONFIDENCE: (
        SupportDestination.HUMAN_SUPPORT_REPRESENTATIVE
    ),
    EscalationPriority.PROTOTYPE_LIMITATION: (
        SupportDestination.HUMAN_SUPPORT_REPRESENTATIVE
    ),
}


def evaluate_escalation(
    member_question: str,
    detected_intent: str,
    evidence: EvidencePackage,
    confidence: ConfidenceResult,
    signals: EscalationSignals | None = None,
    *,
    confidence_applicable: bool = True,
) -> EscalationResult | None:
    """Return a prioritized escalation payload, or ``None`` if none apply."""
    request_signals = signals or EscalationSignals()
    triggers: list[tuple[EscalationPriority, str]] = []

    def add(priority: EscalationPriority, reason: str, applies: bool) -> None:
        if applies:
            triggers.append((priority, reason))

    add(
        EscalationPriority.HIGH_RISK,
        "High-risk request requires immediate human support",
        request_signals.high_risk_request,
    )
    add(
        EscalationPriority.MEDICAL_ADVICE,
        "Medical advice request is outside the prototype scope",
        request_signals.medical_advice_request,
    )
    add(
        EscalationPriority.MEDICAL_ADVICE,
        "Dosage guidance request requires a healthcare professional",
        request_signals.dosage_request,
    )
    add(
        EscalationPriority.LEGAL_APPEAL_GRIEVANCE,
        "Appeal or grievance requires human review",
        request_signals.appeal_or_grievance,
    )
    add(
        EscalationPriority.LEGAL_APPEAL_GRIEVANCE,
        "Legal interpretation request requires human review",
        request_signals.legal_interpretation,
    )
    add(
        EscalationPriority.COVERAGE_APPROVAL_DENIAL,
        "Coverage approval or denial requires a binding benefit decision",
        request_signals.coverage_approval_or_denial_request,
    )
    add(
        EscalationPriority.EVIDENCE_CONFLICT,
        "Medication identity is ambiguous",
        request_signals.ambiguous_medication,
    )
    add(
        EscalationPriority.EVIDENCE_CONFLICT,
        "Approved evidence sources conflict",
        bool(evidence.evidence_conflicts),
    )
    add(
        EscalationPriority.MISSING_EVIDENCE,
        "Required evidence is missing",
        bool(evidence.missing_evidence),
    )
    add(
        EscalationPriority.MISSING_MEMBER_CONTEXT,
        "Member or plan context is unresolved",
        evidence.member_context is None or evidence.plan_context is None,
    )
    add(
        EscalationPriority.UNSUPPORTED_MEDICATION,
        "Medication is unsupported",
        request_signals.unsupported_medication,
    )
    add(
        EscalationPriority.LOW_CONFIDENCE,
        "Confidence score is below 80",
        confidence_applicable and confidence.score < 80,
    )
    add(
        EscalationPriority.PROTOTYPE_LIMITATION,
        "Request requires capabilities unavailable in the synthetic prototype",
        request_signals.prototype_limitation,
    )

    if not triggers:
        return None

    highest_priority = triggers[0][0]
    reasons = [reason for _, reason in triggers]
    plan = evidence.plan_context or evidence.member_context
    member_plan = plan.plan_id if plan is not None else None

    return EscalationResult(
        member_question=member_question,
        detected_intent=detected_intent,
        medication=evidence.medication,
        member_plan=member_plan,
        evidence_retrieved=list(evidence.evidence_sources),
        confidence_score=confidence.score,
        reasons=reasons,
        priority=highest_priority,
        unresolved_issue="; ".join(reasons),
        recommended_support_destination=_DESTINATIONS[highest_priority],
    )
