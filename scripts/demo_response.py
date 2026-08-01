"""Print a deterministic coverage response as JSON."""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.confidence import score_confidence
from app.services.escalation import evaluate_escalation
from app.services.evidence_builder import build_evidence_package
from app.services.response_builder import build_coverage_response


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build and print a deterministic coverage response.",
    )
    parser.add_argument("member_name")
    parser.add_argument("medication_name")
    parser.add_argument("--plan-id")
    args = parser.parse_args()

    evidence = build_evidence_package(
        args.member_name,
        args.medication_name,
        args.plan_id,
    )
    confidence = score_confidence(evidence)
    escalation = evaluate_escalation(
        member_question=f"Is {args.medication_name} covered?",
        detected_intent="coverage_lookup",
        evidence=evidence,
        confidence=confidence,
    )
    response = build_coverage_response(evidence, confidence, escalation)
    print(response.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
