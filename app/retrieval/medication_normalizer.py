"""Conservative, deterministic medication-name normalization."""

from collections.abc import Mapping
import re
import unicodedata


MEDICATION_ALIASES: dict[str, str] = {
    "Ozempic": "Ozempic",
    "Wegovy": "Wegovy",
    "Metformin": "Metformin",
    "Metformin HCl": "Metformin",
    "Metformin Hydrochloride": "Metformin",
    "Jardiance": "Jardiance",
    "Farxiga": "Farxiga",
    "Victoza": "Victoza",
}


def _normalization_key(value: str) -> str:
    """Create an exact comparison key with harmless formatting removed."""
    without_punctuation = "".join(
        character
        for character in value.strip()
        if not unicodedata.category(character).startswith("P")
    )
    return re.sub(r"\s+", " ", without_punctuation).casefold()


def normalize_medication_name(
    medication_name: object,
    aliases: Mapping[str, str] = MEDICATION_ALIASES,
) -> str | None:
    """Return a configured canonical name, or ``None`` when unresolved.

    Only exact matches after trimming, case folding, punctuation removal, and
    whitespace collapsing are accepted. Unsupported or ambiguous names are
    never guessed.
    """
    if not isinstance(medication_name, str):
        return None

    key = _normalization_key(medication_name)
    if not key:
        return None

    normalized_aliases: dict[str, str] = {}
    for alias, canonical_name in aliases.items():
        alias_key = _normalization_key(alias)
        existing = normalized_aliases.get(alias_key)
        if existing is not None and existing != canonical_name:
            raise ValueError(
                f"Ambiguous medication alias '{alias}' maps to both "
                f"'{existing}' and '{canonical_name}'"
            )
        normalized_aliases[alias_key] = canonical_name

    return normalized_aliases.get(key)
