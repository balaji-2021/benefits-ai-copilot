"""Exact member profile lookup utilities."""

import pandas as pd


REQUIRED_LOOKUP_COLUMNS = frozenset(
    {"member_name", "plan_id", "plan_name", "active_plan"}
)


class MemberLookupError(LookupError):
    """Base exception for member lookup failures."""


class MemberNotFoundError(MemberLookupError):
    """Raised when no member has the requested exact name."""


class NoActivePlanError(MemberLookupError):
    """Raised when a member exists but has no active plan."""


def lookup_member_active_plans(
    member_profiles: pd.DataFrame,
    member_name: str,
) -> pd.DataFrame:
    """Return every active plan for an exact, case-insensitive member name.

    Matching uses Unicode case folding only. It does not perform partial,
    fuzzy, whitespace-normalized, or LLM-based matching.
    """
    missing_columns = sorted(
        REQUIRED_LOOKUP_COLUMNS.difference(member_profiles.columns)
    )
    if missing_columns:
        missing = ", ".join(missing_columns)
        raise ValueError(
            f"Member profile data is missing required lookup columns: {missing}"
        )

    if not isinstance(member_name, str) or not member_name:
        raise ValueError("member_name must be a non-empty string")

    exact_matches = member_profiles.loc[
        member_profiles["member_name"].astype(str).str.casefold()
        == member_name.casefold()
    ]

    if exact_matches.empty:
        raise MemberNotFoundError(f"Member not found: {member_name}")

    active_mask = exact_matches["active_plan"].map(
        lambda value: str(value).casefold() == "true"
    )
    active_plans = exact_matches.loc[active_mask]

    if active_plans.empty:
        raise NoActivePlanError(
            f"Member '{member_name}' was found but has no active plan"
        )

    return active_plans.copy().reset_index(drop=True)
