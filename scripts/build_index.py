"""Build the persistent local index for approved evidence documents."""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.retrieval.vector_store import build_vector_index


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the local approved-document Chroma index.",
    )
    parser.add_argument("--policy-dir", default="policy_documents")
    parser.add_argument("--benefit-summary-dir", default="benefit_summaries")
    parser.add_argument("--persist-directory", default="vector_db")
    parser.add_argument("--collection-name", default="approved_evidence")
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--chunk-overlap", type=int, default=100)
    args = parser.parse_args()

    result = build_vector_index(
        policy_dir=args.policy_dir,
        benefit_summary_dir=args.benefit_summary_dir,
        persist_directory=args.persist_directory,
        collection_name=args.collection_name,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
    )
    print(
        f"Indexed {result.chunk_count} chunks from "
        f"{result.document_count} document records in "
        f"{result.persist_directory}."
    )


if __name__ == "__main__":
    main()
