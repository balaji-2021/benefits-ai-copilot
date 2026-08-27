"""Tests for conservative medication-name normalization."""

import pytest

from app.retrieval.medication_normalizer import normalize_medication_name


@pytest.mark.parametrize(
    ("raw_name", "expected"),
    [
        ("  ozempic  ", "Ozempic"),
        ("WEGOVY", "Wegovy"),
        ("MetFormin", "Metformin"),
        ("Jardiance!!!", "Jardiance"),
        ("Farxiga...", "Farxiga"),
        ("'Victoza'", "Victoza"),
    ],
)
def test_normalizes_whitespace_casing_and_punctuation(
    raw_name: str,
    expected: str,
) -> None:
    assert normalize_medication_name(raw_name) == expected


@pytest.mark.parametrize(
    "configured_alias",
    ["metformin hcl", "Metformin Hydrochloride"],
)
def test_supports_explicitly_configured_aliases(
    configured_alias: str,
) -> None:
    assert normalize_medication_name(configured_alias) == "Metformin"


@pytest.mark.parametrize(
    "uncertain_name",
    [
        "Ozempik",
        "Ozem",
        "semaglutide",
        "diabetes pill",
        "Jardiance or Farxiga",
        "",
        "   ",
        None,
        123,
    ],
)
def test_returns_unresolved_for_unsupported_or_uncertain_names(
    uncertain_name: object,
) -> None:
    assert normalize_medication_name(uncertain_name) is None


def test_supports_caller_configured_aliases_only() -> None:
    aliases = {
        "Medication A": "Canonical Medication",
        "Med-A": "Canonical Medication",
    }

    assert (
        normalize_medication_name("med-a", aliases)
        == "Canonical Medication"
    )
    assert normalize_medication_name("Med B", aliases) is None


def test_rejects_ambiguous_configured_aliases() -> None:
    aliases = {
        "Med-A": "Medication One",
        "MedA": "Medication Two",
    }

    with pytest.raises(ValueError, match=r"Ambiguous medication alias"):
        normalize_medication_name("MedA", aliases)


def test_does_not_use_substring_or_fuzzy_matching() -> None:
    assert normalize_medication_name("Ozempic injection") is None
    assert normalize_medication_name("Wegovey") is None
