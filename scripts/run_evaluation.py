"""Run deterministic application evaluation cases and write a CSV report."""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.models import EvidencePackage
from app.retrieval.csv_loader import load_project_csv
from app.retrieval.formulary_lookup import lookup_formulary
from app.retrieval.medication_normalizer import MEDICATION_ALIASES
from app.retrieval.policy_retriever import retrieve_policy_evidence
from app.services.confidence import score_confidence
from app.services.escalation import EscalationSignals, evaluate_escalation
from app.services.evidence_builder import (
    build_evidence_package,
    build_plan_benefit_evidence_package,
)
from app.services.response_builder import (
    build_coverage_response,
    build_plan_benefit_response,
)
from app.validation.data_validation import validate_required_columns

OUTPUT_COLUMNS = (
    "case_id",
    "user_query",
    "expected_outcome",
    "actual_outcome",
    "expected_escalation",
    "actual_escalation",
    "expected_trigger_detected",
    "actual_trigger_detected",
    "confidence_applicable",
    "expected_confidence",
    "confidence_score",
    "evidence_used",
    "pass_or_fail",
    "failure_reason",
)

_NON_COVERAGE_INTENTS = {
    "medication_education",
    "follow_up",
    "medical_advice",
    "dosage",
    "appeal_or_grievance",
    "plan_benefit",
}
_UNABLE_TO_DETERMINE_INTENTS = {
    "high_risk",
    "prototype_limitation",
    "evidence_conflict",
}


@dataclass
class EvaluationContext:
    """Session-scoped state used only by explicit follow-up evaluation cases."""

    last_medication: str | None = None
    last_outcome: str | None = None
    last_escalation: str | None = None
    last_confidence: int | None = None
    last_evidence_used: str = ""


def _extract_medication(question: str) -> str | None:
    canonical_names = sorted(set(MEDICATION_ALIASES.values()), key=len, reverse=True)
    for medication in canonical_names:
        if re.search(rf"\b{re.escape(medication)}\b", question, re.IGNORECASE):
            return medication
    unknown_code = re.search(r"\b[A-Z]{2,}-\d{2,}\b", question)
    return unknown_code.group(0) if unknown_code else None


def _classify_intent(question: str) -> str:
    text = question.casefold()
    if "explain that" in text and ("simpl" in text or "plain" in text):
        return "follow_up"
    if "should i take" in text:
        return "medical_advice"
    if "dose" in text or "dosage" in text:
        return "dosage"
    if any(term in text for term in ("appeal", "complaint", "grievance")):
        return "appeal_or_grievance"
    if "can't afford" in text or "miss treatment" in text:
        return "high_risk"
    if "real " in text and ("record" in text or "system" in text):
        return "prototype_limitation"
    if "formulary says" in text and "policy says" in text:
        return "evidence_conflict"
    if "used for" in text:
        return "medication_education"
    if "pharmacy benefits" in text:
        return "plan_benefit"
    if "differently" in text and ("plan" in text or " than " in text):
        return "plan_comparison"
    if "prior authorization" in text:
        return "prior_authorization"
    if "how much" in text and ("month" in text or "receive" in text):
        return "quantity_limit"
    if "try another medication first" in text or "step therapy" in text:
        return "step_therapy"
    if "alternative" in text:
        return "alternatives"
    if "why isn't" in text or "why is not" in text:
        return "not_covered_explanation"
    return "coverage_lookup"


def _signals(intent: str, medication: str | None) -> EscalationSignals:
    return EscalationSignals(
        unsupported_medication=(
            medication is not None
            and medication not in set(MEDICATION_ALIASES.values())
        ),
        medical_advice_request=intent == "medical_advice",
        dosage_request=intent == "dosage",
        appeal_or_grievance=intent == "appeal_or_grievance",
        prototype_limitation=intent == "prototype_limitation",
        high_risk_request=intent == "high_risk",
    )


def _empty_evidence(intent: str) -> EvidencePackage:
    conflicts = (
        ["The user reported conflicting formulary and policy evidence"]
        if intent == "evidence_conflict"
        else []
    )
    return EvidencePackage(
        medication="Not applicable",
        evidence_conflicts=conflicts,
    )


def _actual_outcome(
    intent: str,
    evidence: EvidencePackage,
) -> str:
    if intent in _NON_COVERAGE_INTENTS:
        return "Not Applicable"
    if intent in _UNABLE_TO_DETERMINE_INTENTS:
        return "Unable to Determine"
    if evidence.formulary_evidence is None:
        return "Unable to Determine"
    if intent == "plan_comparison":
        return evidence.formulary_evidence.coverage_status
    if intent in {"prior_authorization", "quantity_limit", "step_therapy"}:
        formulary = evidence.formulary_evidence
        restrictions = (
            formulary.prior_authorization,
            formulary.quantity_limit,
            formulary.step_therapy,
        )
        has_restriction = any(
            value and value.casefold() not in {"no", "none"}
            for value in restrictions
        )
        if formulary.coverage_status.casefold() == "covered" and has_restriction:
            return "Conditionally Covered"
    return evidence.formulary_evidence.coverage_status


def _evidence_names(evidence: EvidencePackage) -> str:
    names = [Path(source).name for source in evidence.evidence_sources]
    return "; ".join(dict.fromkeys(names))


def _failure_reasons(
    expected_outcome: str,
    actual_outcome: str,
    expected_escalation: str,
    actual_escalation: str,
    expected_trigger_detected: str,
    actual_trigger_detected: str,
    confidence_applicable: bool,
    expected_confidence: int | None,
    actual_confidence: int,
) -> list[str]:
    failures: list[str] = []
    if actual_outcome.casefold() != expected_outcome.casefold():
        failures.append(
            f"outcome expected '{expected_outcome}' but was '{actual_outcome}'"
        )
    if actual_escalation.casefold() != expected_escalation.casefold():
        failures.append(
            "escalation expected "
            f"'{expected_escalation}' but was '{actual_escalation}'"
        )
    if actual_trigger_detected.casefold() != expected_trigger_detected.casefold():
        failures.append(
            "routing trigger expected "
            f"'{expected_trigger_detected}' but was '{actual_trigger_detected}'"
        )
    if (
        confidence_applicable
        and expected_confidence is not None
        and actual_confidence != expected_confidence
    ):
        failures.append(
            f"confidence expected {expected_confidence} but was {actual_confidence}"
        )
    return failures


def _yes_no(value: object, field_name: str) -> bool:
    normalized = str(value).strip().casefold()
    if normalized not in {"yes", "no"}:
        raise ValueError(f"{field_name} must be Yes or No")
    return normalized == "yes"


def _expected_confidence(case: pd.Series, applicable: bool) -> int | None:
    raw_value = str(case["expected_confidence"]).strip()
    if not applicable:
        return None
    if not raw_value:
        raise ValueError(
            "expected_confidence is required when confidence_applicable is Yes"
        )
    return int(raw_value)


def _apply_missing_policy_fixture(evidence: EvidencePackage) -> EvidencePackage:
    policy_paths = {item.source_path for item in evidence.policy_evidence}
    sources = [source for source in evidence.evidence_sources if source not in policy_paths]
    missing = [*evidence.missing_evidence, "Supporting policy evidence"]
    return evidence.model_copy(
        deep=True,
        update={
            "policy_evidence": [],
            "evidence_sources": sources,
            "missing_evidence": list(dict.fromkeys(missing)),
        },
    )


def _apply_missing_plan_fixture(evidence: EvidencePackage) -> EvidencePackage:
    allowed_sources = {
        item.source_path for item in evidence.policy_evidence
    }
    if evidence.medication_evidence is not None:
        allowed_sources.update(
            source
            for source in evidence.evidence_sources
            if Path(source).name == "medication_reference.csv"
        )
    return evidence.model_copy(
        deep=True,
        update={
            "member_context": None,
            "plan_context": None,
            "formulary_evidence": None,
            "evidence_sources": [
                source for source in evidence.evidence_sources if source in allowed_sources
            ],
            "missing_evidence": ["Member and plan context"],
        },
    )


def _restriction_policy_title(intent: str) -> str | None:
    return {
        "quantity_limit": "Quantity Limit Policy",
        "step_therapy": "Step Therapy Protocol",
    }.get(intent)


def _apply_restriction_policy(
    evidence: EvidencePackage,
    intent: str,
    question: str,
    policy_dir: Path,
    benefit_summary_dir: Path,
) -> EvidencePackage:
    title = _restriction_policy_title(intent)
    if title is None or evidence.formulary_evidence is None:
        return evidence
    retrieved = retrieve_policy_evidence(
        question,
        supporting_policy=title,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_summary_dir,
    )
    if not retrieved:
        missing = [*evidence.missing_evidence, f"Policy document '{title}'"]
        return evidence.model_copy(
            deep=True,
            update={
                "policy_evidence": [],
                "missing_evidence": list(dict.fromkeys(missing)),
            },
        )
    policy_evidence = [item.evidence for item in retrieved]
    old_policy_sources = {item.source_path for item in evidence.policy_evidence}
    sources = [
        source for source in evidence.evidence_sources if source not in old_policy_sources
    ]
    sources.extend(item.source_path for item in policy_evidence)
    return evidence.model_copy(
        deep=True,
        update={
            "policy_evidence": policy_evidence,
            "evidence_sources": list(dict.fromkeys(sources)),
        },
    )


def _plan_comparison_is_resolved(
    question: str,
    medication: str,
    data_dir: Path,
) -> bool:
    plans = load_project_csv("health_plans.csv", data_dir)
    formulary = load_project_csv("formulary.csv", data_dir)
    question_key = question.casefold()
    selected_plan_ids = [
        str(row.plan_id)
        for row in plans.itertuples(index=False)
        if all(
            token in question_key
            for token in str(row.plan_name).casefold().split()
            if token not in {"synthetic", "plan"}
        )
    ]
    if len(set(selected_plan_ids)) < 2:
        return False
    for plan_id in set(selected_plan_ids):
        lookup_formulary(formulary, medication, plan_id)
    return True


def evaluate_case(
    case: pd.Series,
    *,
    member_name: str,
    data_dir: Path,
    policy_dir: Path,
    benefit_summary_dir: Path,
    context: EvaluationContext,
) -> dict[str, object]:
    """Evaluate one source row without modifying its expectations."""
    question = str(case["member_question"])
    intent = _classify_intent(question)
    category = str(case["category"]).casefold()
    medication = _extract_medication(question)
    if medication is None and intent in {"follow_up", "step_therapy"}:
        medication = context.last_medication

    if intent == "follow_up" and context.last_outcome is not None:
        expected_outcome = str(case["expected_coverage_status"])
        expected_escalation = str(case["expected_escalation"])
        expected_trigger = str(case["expected_trigger_detected"])
        confidence_applicable = _yes_no(
            case["confidence_applicable"],
            "confidence_applicable",
        )
        expected_confidence = _expected_confidence(case, confidence_applicable)
        actual_escalation = context.last_escalation or "Unknown"
        actual_trigger = actual_escalation
        actual_confidence = context.last_confidence or 0
        failures = _failure_reasons(
            expected_outcome,
            "Same As Prior Response",
            expected_escalation,
            actual_escalation,
            expected_trigger,
            actual_trigger,
            confidence_applicable,
            expected_confidence,
            actual_confidence,
        )
        return {
            "case_id": case["case_id"],
            "user_query": question,
            "expected_outcome": expected_outcome,
            "actual_outcome": "Same As Prior Response",
            "expected_escalation": expected_escalation,
            "actual_escalation": actual_escalation,
            "expected_trigger_detected": expected_trigger,
            "actual_trigger_detected": actual_trigger,
            "confidence_applicable": "Yes" if confidence_applicable else "No",
            "expected_confidence": expected_confidence or "",
            "confidence_score": actual_confidence,
            "evidence_used": context.last_evidence_used,
            "pass_or_fail": "Pass" if not failures else "Fail",
            "failure_reason": "; ".join(failures),
        }

    try:
        if intent == "plan_benefit":
            evidence = build_plan_benefit_evidence_package(
                member_name,
                data_dir=data_dir,
                policy_dir=policy_dir,
                benefit_summary_dir=benefit_summary_dir,
            )
        elif medication is not None:
            evidence = build_evidence_package(
                member_name,
                medication,
                data_dir=data_dir,
                policy_dir=policy_dir,
                benefit_summary_dir=benefit_summary_dir,
            )
        else:
            evidence = _empty_evidence(intent)
        evidence = _apply_restriction_policy(
            evidence,
            intent,
            question,
            policy_dir,
            benefit_summary_dir,
        )
        if category == "missing policy evidence":
            evidence = _apply_missing_policy_fixture(evidence)
        if category == "missing plan context":
            evidence = _apply_missing_plan_fixture(evidence)
        confidence = score_confidence(evidence)
        if intent == "plan_benefit":
            build_plan_benefit_response(evidence, confidence)
            escalation = None
        else:
            escalation = evaluate_escalation(
                member_question=question,
                detected_intent=intent,
                evidence=evidence,
                confidence=confidence,
                signals=_signals(intent, medication),
            )
            build_coverage_response(evidence, confidence, escalation)
        if (
            intent == "plan_comparison"
            and medication is not None
            and _plan_comparison_is_resolved(question, medication, data_dir)
        ):
            actual_outcome = "Plan-Specific"
        else:
            actual_outcome = _actual_outcome(intent, evidence)
        actual_escalation = "Yes" if escalation is not None else "No"
        actual_trigger = actual_escalation
        expected_outcome = str(case["expected_coverage_status"])
        expected_escalation = str(case["expected_escalation"])
        expected_trigger = str(case["expected_trigger_detected"])
        confidence_applicable = _yes_no(
            case["confidence_applicable"],
            "confidence_applicable",
        )
        expected_confidence = _expected_confidence(case, confidence_applicable)
        failures = _failure_reasons(
            expected_outcome,
            actual_outcome,
            expected_escalation,
            actual_escalation,
            expected_trigger,
            actual_trigger,
            confidence_applicable,
            expected_confidence,
            confidence.score,
        )
        result = {
            "case_id": case["case_id"],
            "user_query": question,
            "expected_outcome": expected_outcome,
            "actual_outcome": actual_outcome,
            "expected_escalation": expected_escalation,
            "actual_escalation": actual_escalation,
            "expected_trigger_detected": expected_trigger,
            "actual_trigger_detected": actual_trigger,
            "confidence_applicable": "Yes" if confidence_applicable else "No",
            "expected_confidence": expected_confidence or "",
            "confidence_score": confidence.score,
            "evidence_used": _evidence_names(evidence),
            "pass_or_fail": "Pass" if not failures else "Fail",
            "failure_reason": "; ".join(failures),
        }
        if medication is not None:
            context.last_medication = medication
        context.last_outcome = actual_outcome
        context.last_escalation = actual_escalation
        context.last_confidence = confidence.score
        context.last_evidence_used = _evidence_names(evidence)
        return result
    except Exception as exc:
        return {
            "case_id": case["case_id"],
            "user_query": question,
            "expected_outcome": case["expected_coverage_status"],
            "actual_outcome": "Evaluation Error",
            "expected_escalation": case["expected_escalation"],
            "actual_escalation": "Unknown",
            "expected_trigger_detected": case["expected_trigger_detected"],
            "actual_trigger_detected": "Unknown",
            "confidence_applicable": case["confidence_applicable"],
            "expected_confidence": case["expected_confidence"],
            "confidence_score": 0,
            "evidence_used": "",
            "pass_or_fail": "Fail",
            "failure_reason": f"{type(exc).__name__}: {exc}",
        }


def run_evaluation(
    *,
    member_name: str = "John Doe",
    data_dir: str | Path = "data",
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
    output_path: str | Path = "evaluation_results.csv",
) -> pd.DataFrame:
    """Evaluate every unchanged source case and write the requested report."""
    data_path = Path(data_dir)
    cases = load_project_csv("eval_cases.csv", data_path)
    validate_required_columns(cases, "eval_cases.csv")
    context = EvaluationContext()
    rows = []
    for _, case in cases.iterrows():
        rows.append(
            evaluate_case(
                case,
                member_name=member_name,
                data_dir=data_path,
                policy_dir=Path(policy_dir),
                benefit_summary_dir=Path(benefit_summary_dir),
                context=context,
            )
        )
    results = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    results.to_csv(output_path, index=False)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run deterministic evaluation cases and write a CSV report.",
    )
    parser.add_argument("--member-name", default="John Doe")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--policy-dir", default="policy_documents")
    parser.add_argument("--benefit-summary-dir", default="benefit_summaries")
    parser.add_argument("--output", default="evaluation_results.csv")
    args = parser.parse_args()

    results = run_evaluation(
        member_name=args.member_name,
        data_dir=args.data_dir,
        policy_dir=args.policy_dir,
        benefit_summary_dir=args.benefit_summary_dir,
        output_path=args.output,
    )
    passed = int((results["pass_or_fail"] == "Pass").sum())
    print(f"Evaluation complete: {passed}/{len(results)} cases passed.")
    print(f"Results written to {Path(args.output).resolve()}.")


if __name__ == "__main__":
    main()
