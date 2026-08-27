"""Tests for approved project document loading."""

import os
from pathlib import Path

import pytest
from pypdf import PdfWriter

from app.retrieval.document_loader import (
    DocumentLoadError,
    UnapprovedDocumentPathError,
    UnsupportedDocumentTypeError,
    load_approved_documents,
    load_document,
)


@pytest.fixture
def approved_directories(tmp_path: Path) -> tuple[Path, Path]:
    policy_dir = tmp_path / "policy_documents"
    benefit_dir = tmp_path / "benefit_summaries"
    policy_dir.mkdir()
    benefit_dir.mkdir()
    return policy_dir, benefit_dir


def test_loads_markdown_with_source_metadata(
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    document = policy_dir / "coverage_policy.md"
    document.write_text("# Coverage policy\n\nStored policy text.\n", encoding="utf-8")

    result = load_document(
        document,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert result == [
        {
            "filename": "coverage_policy.md",
            "source_path": str(document.resolve()),
            "document_category": "policy",
            "page_number": None,
            "content_text": "# Coverage policy\n\nStored policy text.\n",
        }
    ]


def test_loads_plain_text_as_benefit_summary(
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    document = benefit_dir / "summary.txt"
    document.write_text("Stored benefit text.", encoding="utf-8")

    result = load_document(
        document,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert result[0]["document_category"] == "benefit_summary"
    assert result[0]["content_text"] == "Stored benefit text."
    assert result[0]["page_number"] is None


def test_loads_one_record_per_pdf_page(
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    document = policy_dir / "paged_policy.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)
    with document.open("wb") as stream:
        writer.write(stream)

    result = load_document(
        document,
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert [record["page_number"] for record in result] == [1, 2]
    assert all(record["filename"] == "paged_policy.pdf" for record in result)
    assert all(record["content_text"] == "" for record in result)


def test_rejects_document_outside_approved_directories(
    tmp_path: Path,
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    outside_document = tmp_path / "unapproved.txt"
    outside_document.write_text("Not approved", encoding="utf-8")

    with pytest.raises(
        UnapprovedDocumentPathError,
        match=r"outside approved project directories",
    ):
        load_document(
            outside_document,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_dir,
        )


def test_rejects_symlink_escape_from_approved_directory(
    tmp_path: Path,
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    outside_document = tmp_path / "outside.txt"
    outside_document.write_text("Not approved", encoding="utf-8")
    symlink = policy_dir / "linked.txt"
    symlink.symlink_to(outside_document)

    with pytest.raises(UnapprovedDocumentPathError):
        load_document(
            symlink,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_dir,
        )


def test_rejects_unsupported_document_type(
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    document = policy_dir / "policy.docx"
    document.write_bytes(b"unsupported")

    with pytest.raises(UnsupportedDocumentTypeError, match=r"\.docx"):
        load_document(
            document,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_dir,
        )


def test_reports_invalid_pdf_clearly(
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    document = policy_dir / "invalid.pdf"
    document.write_bytes(b"not a pdf")

    with pytest.raises(DocumentLoadError, match=r"Unable to read PDF document"):
        load_document(
            document,
            policy_dir=policy_dir,
            benefit_summary_dir=benefit_dir,
        )


def test_reports_unreadable_text_file(
    approved_directories: tuple[Path, Path],
) -> None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("File permissions are not enforceable for the root user")

    policy_dir, benefit_dir = approved_directories
    document = policy_dir / "unreadable.txt"
    document.write_text("content", encoding="utf-8")
    document.chmod(0)

    try:
        with pytest.raises(DocumentLoadError, match=r"Unable to read text document"):
            load_document(
                document,
                policy_dir=policy_dir,
                benefit_summary_dir=benefit_dir,
            )
    finally:
        document.chmod(0o600)


def test_loads_all_supported_approved_documents(
    approved_directories: tuple[Path, Path],
) -> None:
    policy_dir, benefit_dir = approved_directories
    (policy_dir / "policy.md").write_text("Policy", encoding="utf-8")
    (policy_dir / "ignored.bin").write_bytes(b"ignored")
    (benefit_dir / "benefit.txt").write_text("Benefit", encoding="utf-8")

    result = load_approved_documents(
        policy_dir=policy_dir,
        benefit_summary_dir=benefit_dir,
    )

    assert {record["filename"] for record in result} == {
        "policy.md",
        "benefit.txt",
    }


def test_missing_approved_directory_is_reported(tmp_path: Path) -> None:
    with pytest.raises(
        FileNotFoundError,
        match=r"Approved document directory not found",
    ):
        load_approved_documents(
            policy_dir=tmp_path / "missing-policies",
            benefit_summary_dir=tmp_path / "missing-benefits",
        )
