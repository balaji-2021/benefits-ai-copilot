"""Tests for local prototype feedback capture."""

import csv
from datetime import datetime, timezone

import pytest

from app.services.feedback import FEEDBACK_COLUMNS, save_prototype_feedback


def test_feedback_is_appended_with_only_approved_fields(tmp_path) -> None:
    output = tmp_path / "generated" / "feedback.csv"
    recorded_at = datetime(2026, 7, 31, 12, 30, tzinfo=timezone.utc)

    save_prototype_feedback(
        satisfaction_score=4,
        comment="Clear result",
        question="Is Ozempic covered?",
        result="Covered",
        confidence=100,
        escalated=False,
        output_path=output,
        timestamp=recorded_at,
    )
    save_prototype_feedback(
        satisfaction_score=2,
        comment=None,
        question="Is ABC-999 covered?",
        result="Unable to determine",
        confidence=30,
        escalated=True,
        output_path=output,
        timestamp=recorded_at,
    )

    with output.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert tuple(rows[0]) == FEEDBACK_COLUMNS
    assert len(rows) == 2
    assert rows[0] == {
        "satisfaction_score": "4",
        "comment": "Clear result",
        "question": "Is Ozempic covered?",
        "result": "Covered",
        "confidence": "100",
        "escalation_status": "No",
        "timestamp": "2026-07-31T12:30:00+00:00",
    }
    assert rows[1]["comment"] == ""
    assert rows[1]["escalation_status"] == "Yes"


def test_feedback_redacts_common_secret_formats(tmp_path) -> None:
    output = tmp_path / "feedback.csv"

    save_prototype_feedback(
        satisfaction_score=3,
        comment="API_KEY=top-secret-value bearer private.token.value",
        question="token=private-value Is Ozempic covered?",
        result="Covered",
        confidence=80,
        escalated=False,
        output_path=output,
    )

    contents = output.read_text(encoding="utf-8")
    assert "top-secret-value" not in contents
    assert "private.token.value" not in contents
    assert "private-value" not in contents
    assert "[REDACTED]" in contents


@pytest.mark.parametrize("score", [0, 6, True])
def test_invalid_satisfaction_score_is_rejected(tmp_path, score) -> None:
    with pytest.raises(ValueError, match="integer from 1 to 5"):
        save_prototype_feedback(
            satisfaction_score=score,
            comment="",
            question="Is Ozempic covered?",
            result="Covered",
            confidence=100,
            escalated=False,
            output_path=tmp_path / "feedback.csv",
        )
