"""Deterministic confidence scoring defined by the business rules."""

from app.models import ConfidenceResult, EvidencePackage

EXACT_FORMULARY_MATCH = "Exact formulary match"
SUPPORTING_POLICY_RETRIEVED = "Supporting policy retrieved"
NO_EVIDENCE_CONFLICTS = "No evidence conflicts"
MEMBER_AND_PLAN_RESOLVED = "Member and plan resolved"

FORMULARY_POINTS = 40
POLICY_POINTS = 30
NO_CONFLICT_POINTS = 20
MEMBER_PLAN_POINTS = 10
RESPONSE_THRESHOLD = 80


def score_confidence(evidence: EvidencePackage) -> ConfidenceResult:
    """Score an evidence package without inference or adjustable weights."""
    component_results = (
        (EXACT_FORMULARY_MATCH, evidence.formulary_evidence is not None),
        (SUPPORTING_POLICY_RETRIEVED, bool(evidence.policy_evidence)),
        (NO_EVIDENCE_CONFLICTS, not evidence.evidence_conflicts),
        (
            MEMBER_AND_PLAN_RESOLVED,
            evidence.member_context is not None and evidence.plan_context is not None,
        ),
    )
    awarded = [name for name, present in component_results if present]
    missing = [name for name, present in component_results if not present]

    formulary_points = FORMULARY_POINTS if component_results[0][1] else 0
    policy_points = POLICY_POINTS if component_results[1][1] else 0
    no_conflict_points = NO_CONFLICT_POINTS if component_results[2][1] else 0
    member_plan_points = MEMBER_PLAN_POINTS if component_results[3][1] else 0
    score = (
        formulary_points
        + policy_points
        + no_conflict_points
        + member_plan_points
    )
    meets_threshold = score >= RESPONSE_THRESHOLD

    return ConfidenceResult(
        exact_formulary_match_points=formulary_points,
        supporting_policy_points=policy_points,
        no_evidence_conflicts_points=no_conflict_points,
        member_plan_resolved_points=member_plan_points,
        score=score,
        threshold=RESPONSE_THRESHOLD,
        meets_threshold=meets_threshold,
        awarded_components=awarded,
        missing_components=missing,
        decision="respond" if meets_threshold else "escalate",
    )


def score_plan_benefit_confidence(evidence: EvidencePackage) -> ConfidenceResult:
    """Score plan answers using resolved context and approved plan documents."""
    relevant_document = bool(evidence.benefit_evidence or evidence.policy_evidence)
    resolved = evidence.member_context is not None and evidence.plan_context is not None
    no_conflicts = not evidence.evidence_conflicts
    complete = not evidence.missing_evidence
    score = sum((40 if relevant_document else 0, 30 if complete else 0,
                 20 if no_conflicts else 0, 10 if resolved else 0))
    awarded = [
        label
        for label, present in (
            ("Relevant approved plan document retrieved", relevant_document),
            ("Required plan evidence complete", complete),
            ("No evidence conflicts", no_conflicts),
            ("Member and plan resolved", resolved),
        )
        if present
    ]
    missing = [
        label
        for label, present in (
            ("Relevant approved plan document retrieved", relevant_document),
            ("Required plan evidence complete", complete),
            ("No evidence conflicts", no_conflicts),
            ("Member and plan resolved", resolved),
        )
        if not present
    ]
    return ConfidenceResult(
        exact_formulary_match_points=40 if relevant_document else 0,
        supporting_policy_points=30 if complete else 0,
        no_evidence_conflicts_points=20 if no_conflicts else 0,
        member_plan_resolved_points=10 if resolved else 0,
        score=score,
        meets_threshold=score >= RESPONSE_THRESHOLD,
        awarded_components=awarded,
        missing_components=missing,
        decision="respond" if score >= RESPONSE_THRESHOLD else "escalate",
    )
