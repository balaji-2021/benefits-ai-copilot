"""Pydantic data contracts for evidence-based coverage workflows."""

from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ApplicationModel(BaseModel):
    """Base model that rejects fields outside the documented contracts."""

    model_config = ConfigDict(extra="forbid")


class MemberContext(ApplicationModel):
    """Resolved synthetic member and active-plan context."""

    member_id: str = Field(min_length=1)
    member_name: str = Field(min_length=1)
    plan_id: str = Field(min_length=1)
    plan_name: str = Field(min_length=1)
    active_plan: bool
    age_range: str | None = None
    diagnoses: str | None = None
    prior_medications: str | None = None


class PlanContext(ApplicationModel):
    """Resolved health-plan and pharmacy-benefit context."""

    plan_id: str = Field(min_length=1)
    plan_name: str = Field(min_length=1)
    plan_type: str = Field(min_length=1)
    pharmacy_benefit_design: str = Field(min_length=1)
    formulary_name: str = Field(min_length=1)
    effective_date: date
    status: str = Field(min_length=1)


class FormularyEvidence(ApplicationModel):
    """Exact plan-specific evidence retrieved from the formulary."""

    medication: str = Field(min_length=1)
    plan_id: str = Field(min_length=1)
    coverage_status: str = Field(min_length=1)
    tier: str | None = None
    prior_authorization: str | None = None
    step_therapy: str | None = None
    quantity_limit: str | None = None
    covered_alternatives: str | None = None
    rule_reason: str | None = None
    supporting_policy: str | None = None


class PolicyEvidence(ApplicationModel):
    """Source-backed policy or benefit-summary document evidence."""

    filename: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    document_category: Literal["policy", "benefit_summary"]
    content_text: str
    page_number: int | None = Field(default=None, ge=1)
    chunk_index: int | None = Field(default=None, ge=0)


class MedicationEvidence(ApplicationModel):
    """Education fields retrieved from medication reference data."""

    medication: str = Field(min_length=1)
    indication: str | None = None
    plain_language: str | None = None
    common_side_effects: str | None = None


class MedicationClassEvidence(ApplicationModel):
    """Explicitly configured medication-class entries for one selected plan."""

    medication_class: str = Field(min_length=1)
    plan_id: str = Field(min_length=1)
    formulary_entries: list[FormularyEvidence] = Field(min_length=1)


class EvidencePackage(ApplicationModel):
    """All approved evidence available for one medication request."""

    medication: str = Field(min_length=1)
    member_context: MemberContext | None = None
    plan_context: PlanContext | None = None
    formulary_evidence: FormularyEvidence | None = None
    policy_evidence: list[PolicyEvidence] = Field(default_factory=list)
    benefit_evidence: list[PolicyEvidence] = Field(default_factory=list)
    medication_evidence: MedicationEvidence | None = None
    medication_class_evidence: MedicationClassEvidence | None = None
    evidence_sources: list[str] = Field(default_factory=list)
    evidence_conflicts: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)


class ConfidenceResult(ApplicationModel):
    """Recorded confidence components and decision outcome."""

    exact_formulary_match_points: int = Field(ge=0, le=40)
    supporting_policy_points: int = Field(ge=0, le=30)
    no_evidence_conflicts_points: int = Field(ge=0, le=20)
    member_plan_resolved_points: int = Field(ge=0, le=10)
    score: int = Field(ge=0, le=100)
    threshold: int = Field(default=80, ge=0, le=100)
    meets_threshold: bool
    awarded_components: list[str] = Field(default_factory=list)
    missing_components: list[str] = Field(default_factory=list)
    decision: Literal["respond", "escalate"] = "escalate"
    rationale: list[str] = Field(default_factory=list)


class EscalationPriority(str, Enum):
    """Documented escalation priorities in highest-to-lowest order."""

    HIGH_RISK = "high_risk"
    MEDICAL_ADVICE = "medical_advice"
    LEGAL_APPEAL_GRIEVANCE = "legal_appeal_grievance"
    COVERAGE_APPROVAL_DENIAL = "coverage_approval_denial"
    EVIDENCE_CONFLICT = "evidence_conflict"
    MISSING_EVIDENCE = "missing_evidence"
    MISSING_MEMBER_CONTEXT = "missing_member_context"
    UNSUPPORTED_MEDICATION = "unsupported_medication"
    LOW_CONFIDENCE = "low_confidence"
    PROTOTYPE_LIMITATION = "prototype_limitation"


class SupportDestination(str, Enum):
    """Approved human-support destinations."""

    MEMBER_SERVICES = "Member Services"
    PHARMACY_BENEFITS_SUPPORT = "Pharmacy Benefits Support"
    HEALTHCARE_PROFESSIONAL = "Healthcare Professional"
    HUMAN_SUPPORT_REPRESENTATIVE = "Human Support Representative"


class EscalationResult(ApplicationModel):
    """Complete escalation payload required by the business rules."""

    required: Literal[True] = True
    member_question: str = Field(min_length=1)
    detected_intent: str = Field(min_length=1)
    medication: str | None = None
    member_plan: str | None = None
    evidence_retrieved: list[str]
    confidence_score: int = Field(ge=0, le=100)
    reasons: list[str] = Field(min_length=1)
    priority: EscalationPriority
    unresolved_issue: str = Field(min_length=1)
    recommended_support_destination: SupportDestination


class CoverageResult(ApplicationModel):
    """Structured coverage response without generation or retrieval behavior."""

    detected_intent: str = "coverage_lookup"
    coverage_status: str | None
    plain_language_explanation: str = Field(min_length=1)
    restrictions: list[str] = Field(default_factory=list)
    supporting_evidence: list[str]
    confidence: ConfidenceResult
    recommended_next_steps: list[str]
    evidence_package: EvidencePackage
    escalation: EscalationResult | None = None
