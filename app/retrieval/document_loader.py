"""Load approved policy and benefit documents with citation metadata."""

from pathlib import Path
from typing import TypedDict

from pypdf import PdfReader
from pypdf.errors import PdfReadError


SUPPORTED_DOCUMENT_EXTENSIONS = frozenset({".pdf", ".md", ".markdown", ".txt"})


class DocumentRecord(TypedDict):
    """A source-backed unit of document text and citation metadata."""

    filename: str
    source_path: str
    document_category: str
    page_number: int | None
    content_text: str


class DocumentLoadError(RuntimeError):
    """Raised when an approved document cannot be read."""


class UnapprovedDocumentPathError(DocumentLoadError):
    """Raised when a document is outside the approved project directories."""


class UnsupportedDocumentTypeError(DocumentLoadError):
    """Raised when a document is not PDF, Markdown, or plain text."""


def _resolve_approved_category(
    source_path: Path,
    policy_dir: Path,
    benefit_summary_dir: Path,
) -> str:
    approved_directories = (
        (policy_dir.resolve(), "policy"),
        (benefit_summary_dir.resolve(), "benefit_summary"),
    )

    for approved_dir, category in approved_directories:
        if source_path.is_relative_to(approved_dir):
            return category

    raise UnapprovedDocumentPathError(
        f"Document is outside approved project directories: {source_path}"
    )


def load_document(
    file_path: str | Path,
    *,
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> list[DocumentRecord]:
    """Load one approved document, preserving page metadata for PDFs."""
    requested_path = Path(file_path)
    if not requested_path.is_file():
        raise FileNotFoundError(f"Document file not found: {requested_path}")

    source_path = requested_path.resolve()
    category = _resolve_approved_category(
        source_path,
        Path(policy_dir),
        Path(benefit_summary_dir),
    )
    extension = source_path.suffix.casefold()
    if extension not in SUPPORTED_DOCUMENT_EXTENSIONS:
        raise UnsupportedDocumentTypeError(
            f"Unsupported document type '{source_path.suffix}' for: {source_path}"
        )

    common_metadata = {
        "filename": source_path.name,
        "source_path": str(source_path),
        "document_category": category,
    }

    if extension == ".pdf":
        try:
            reader = PdfReader(source_path)
            return [
                {
                    **common_metadata,
                    "page_number": page_number,
                    "content_text": page.extract_text() or "",
                }
                for page_number, page in enumerate(reader.pages, start=1)
            ]
        except (PdfReadError, OSError, ValueError) as exc:
            raise DocumentLoadError(
                f"Unable to read PDF document '{source_path}': {exc}"
            ) from exc

    try:
        content = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise DocumentLoadError(
            f"Unable to read text document '{source_path}': {exc}"
        ) from exc

    return [
        {
            **common_metadata,
            "page_number": None,
            "content_text": content,
        }
    ]


def load_approved_documents(
    *,
    policy_dir: str | Path = "policy_documents",
    benefit_summary_dir: str | Path = "benefit_summaries",
) -> list[DocumentRecord]:
    """Load every supported file from both approved project directories."""
    approved_directories = (Path(policy_dir), Path(benefit_summary_dir))
    for directory in approved_directories:
        if not directory.is_dir():
            raise FileNotFoundError(
                f"Approved document directory not found: {directory}"
            )

    documents: list[DocumentRecord] = []
    for directory in approved_directories:
        for path in sorted(directory.rglob("*")):
            is_supported_file = (
                path.is_file()
                and path.suffix.casefold() in SUPPORTED_DOCUMENT_EXTENSIONS
            )
            if is_supported_file:
                documents.extend(
                    load_document(
                        path,
                        policy_dir=policy_dir,
                        benefit_summary_dir=benefit_summary_dir,
                    )
                )

    return documents
