"""Reusable utilities for loading project CSV files."""

from pathlib import Path

import pandas as pd
from pandas.errors import EmptyDataError, ParserError


SUPPORTED_CSV_FILES = frozenset(
    {
        "member_profiles.csv",
        "health_plans.csv",
        "formulary.csv",
        "medication_reference.csv",
        "eval_cases.csv",
    }
)


class CSVLoadError(RuntimeError):
    """Raised when a CSV file exists but cannot be loaded."""


def load_csv(file_path: str | Path) -> pd.DataFrame:
    """Load a CSV into a DataFrame while preserving source values as strings.

    Empty cells are returned as empty strings rather than ``NaN``. This avoids
    coercing identifiers and textual source fields into numeric or null types.
    """
    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    try:
        return pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8",
        )
    except (EmptyDataError, ParserError, UnicodeError, OSError) as exc:
        raise CSVLoadError(f"Unable to read CSV file '{path}': {exc}") from exc


def load_project_csv(
    file_name: str,
    data_dir: str | Path = "data",
) -> pd.DataFrame:
    """Load one of the project's supported CSV inputs from the data directory."""
    if file_name not in SUPPORTED_CSV_FILES:
        supported = ", ".join(sorted(SUPPORTED_CSV_FILES))
        raise ValueError(
            f"Unsupported project CSV '{file_name}'. Supported files: {supported}"
        )

    return load_csv(Path(data_dir) / file_name)
