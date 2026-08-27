"""Inspect a deterministic evidence package as JSON."""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.evidence_builder import build_evidence_package


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build and print an evidence package without an LLM.",
    )
    parser.add_argument("member_name")
    parser.add_argument("medication_name")
    parser.add_argument("--plan-id")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--policy-dir", default="policy_documents")
    parser.add_argument("--benefit-summary-dir", default="benefit_summaries")
    args = parser.parse_args()

    package = build_evidence_package(
        args.member_name,
        args.medication_name,
        args.plan_id,
        data_dir=args.data_dir,
        policy_dir=args.policy_dir,
        benefit_summary_dir=args.benefit_summary_dir,
    )
    print(package.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
