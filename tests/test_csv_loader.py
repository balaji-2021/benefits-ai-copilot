"""Tests for reusable CSV loading utilities."""

import os
from pathlib import Path

import pandas as pd
import pytest

from app.retrieval.csv_loader import (
    CSVLoadError,
    SUPPORTED_CSV_FILES,
    load_csv,
    load_project_csv,
)


@pytest.mark.parametrize("file_name", sorted(SUPPORTED_CSV_FILES))
def test_load_project_csv_supports_required_files(
    tmp_path: Path,
    file_name: str,
) -> None:
    (tmp_path / file_name).write_text(
        "record_id,description\n0001,Sample text\n",
        encoding="utf-8",
    )

    result = load_project_csv(file_name, tmp_path)

    assert isinstance(result, pd.DataFrame)
    assert result.to_dict(orient="records") == [
        {"record_id": "0001", "description": "Sample text"}
    ]


def test_load_csv_preserves_identifiers_text_and_blank_values(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "members.csv"
    csv_path.write_text(
        "member_id,plan_id,notes\nM-0001,Plan_001,\n",
        encoding="utf-8",
    )

    result = load_csv(csv_path)

    assert result.loc[0].to_dict() == {
        "member_id": "M-0001",
        "plan_id": "Plan_001",
        "notes": "",
    }
    assert all(dtype == object for dtype in result.dtypes)


def test_load_csv_raises_clear_error_when_file_is_missing(
    tmp_path: Path,
) -> None:
    missing_path = tmp_path / "missing.csv"

    with pytest.raises(FileNotFoundError, match=r"CSV file not found:"):
        load_csv(missing_path)


def test_load_csv_raises_clear_error_for_invalid_utf8(tmp_path: Path) -> None:
    invalid_path = tmp_path / "invalid.csv"
    invalid_path.write_bytes(b"column\n\xff")

    with pytest.raises(CSVLoadError, match=r"Unable to read CSV file"):
        load_csv(invalid_path)


def test_load_csv_raises_clear_error_for_unreadable_file(
    tmp_path: Path,
) -> None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("File permissions are not enforceable for the root user")

    unreadable_path = tmp_path / "unreadable.csv"
    unreadable_path.write_text("column\nvalue\n", encoding="utf-8")
    unreadable_path.chmod(0)

    try:
        with pytest.raises(CSVLoadError, match=r"Unable to read CSV file"):
            load_csv(unreadable_path)
    finally:
        unreadable_path.chmod(0o600)


def test_load_project_csv_rejects_unknown_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"Unsupported project CSV"):
        load_project_csv("unknown.csv", tmp_path)
