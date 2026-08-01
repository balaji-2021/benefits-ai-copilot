"""Local, privacy-conscious storage for prototype feedback."""

import csv
import re
from datetime import datetime, timezone
from pathlib import Path

FEEDBACK_COLUMNS = (
    "satisfaction_score",
    "comment",
    "question",
    "result",
    "confidence",
    "escalation_status",
    "timestamp",
)

_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
    re.compile(
        r"(?i)\b(api[_ -]?key|password|secret|token)\s*[:=]\s*\S+"
    ),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~-]+"),
)


def _redact_secrets(value: str) -> str:
    cleaned = value.strip()
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def save_prototype_feedback(
    *,
    satisfaction_score: int,
    comment: str | None,
    question: str,
    result: str,
    confidence: int,
    escalated: bool,
    output_path: str | Path = "logs/prototype_feedback.csv",
    timestamp: datetime | None = None,
) -> Path:
    """Append only the approved prototype-feedback fields to a local CSV."""
    if isinstance(satisfaction_score, bool) or not 1 <= satisfaction_score <= 5:
        raise ValueError("satisfaction_score must be an integer from 1 to 5")
    if not 0 <= confidence <= 100:
        raise ValueError("confidence must be between 0 and 100")
    if not question.strip():
        raise ValueError("question must be a non-empty string")
    if not result.strip():
        raise ValueError("result must be a non-empty string")

    recorded_at = timestamp or datetime.now(timezone.utc)
    if recorded_at.tzinfo is None:
        recorded_at = recorded_at.replace(tzinfo=timezone.utc)

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    write_header = not destination.exists() or destination.stat().st_size == 0
    row = {
        "satisfaction_score": satisfaction_score,
        "comment": _redact_secrets(comment or ""),
        "question": _redact_secrets(question),
        "result": _redact_secrets(result),
        "confidence": confidence,
        "escalation_status": "Yes" if escalated else "No",
        "timestamp": recorded_at.astimezone(timezone.utc).isoformat(),
    }

    try:
        with destination.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FEEDBACK_COLUMNS)
            if write_header:
                writer.writeheader()
            writer.writerow(row)
    except OSError as exc:
        raise OSError(f"Unable to save prototype feedback to {destination}") from exc
    return destination
