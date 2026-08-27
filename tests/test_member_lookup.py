"""Tests for exact member profile lookup."""

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from app.retrieval.member_lookup import (
    MemberNotFoundError,
    NoActivePlanError,
    lookup_member_active_plans,
)


@pytest.fixture
def member_profiles() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "member_name": "Alex Smith",
                "plan_id": "Plan_Gold",
                "plan_name": "Gold PPO Synthetic Plan",
                "active_plan": "TRUE",
            },
            {
                "member_name": "Alex Smith",
                "plan_id": "Plan_Silver",
                "plan_name": "Silver HMO Synthetic Plan",
                "active_plan": True,
            },
            {
                "member_name": "Alex Smith",
                "plan_id": "Plan_Old",
                "plan_name": "Legacy Plan",
                "active_plan": "FALSE",
            },
            {
                "member_name": "Taylor Jones",
                "plan_id": "Plan_Old",
                "plan_name": "Legacy Plan",
                "active_plan": "FALSE",
            },
        ]
    )


def test_lookup_is_case_insensitive_and_returns_all_active_plans(
    member_profiles: pd.DataFrame,
) -> None:
    result = lookup_member_active_plans(member_profiles, "aLeX sMiTh")

    assert result["plan_id"].tolist() == ["Plan_Gold", "Plan_Silver"]
    assert result["active_plan"].tolist() == ["TRUE", True]


@pytest.mark.parametrize(
    "member_name",
    ["Alex", "Smith", "Alex  Smith", " Alex Smith", "Alex Smith "],
)
def test_lookup_does_not_use_partial_fuzzy_or_whitespace_matching(
    member_profiles: pd.DataFrame,
    member_name: str,
) -> None:
    with pytest.raises(MemberNotFoundError):
        lookup_member_active_plans(member_profiles, member_name)


def test_lookup_distinguishes_member_not_found(
    member_profiles: pd.DataFrame,
) -> None:
    with pytest.raises(MemberNotFoundError, match=r"Member not found: Unknown"):
        lookup_member_active_plans(member_profiles, "Unknown")


def test_lookup_distinguishes_member_with_no_active_plan(
    member_profiles: pd.DataFrame,
) -> None:
    with pytest.raises(
        NoActivePlanError,
        match=r"Taylor Jones.*found but has no active plan",
    ):
        lookup_member_active_plans(member_profiles, "Taylor Jones")


def test_lookup_does_not_modify_member_profiles(
    member_profiles: pd.DataFrame,
) -> None:
    original = member_profiles.copy(deep=True)

    lookup_member_active_plans(member_profiles, "Alex Smith")

    assert_frame_equal(member_profiles, original)


def test_lookup_requires_non_empty_member_name(
    member_profiles: pd.DataFrame,
) -> None:
    with pytest.raises(ValueError, match=r"member_name must be a non-empty string"):
        lookup_member_active_plans(member_profiles, "")


def test_lookup_reports_missing_columns() -> None:
    incomplete_profiles = pd.DataFrame({"member_name": ["Alex Smith"]})

    with pytest.raises(
        ValueError,
        match=r"missing required lookup columns: active_plan, plan_id, plan_name",
    ):
        lookup_member_active_plans(incomplete_profiles, "Alex Smith")
