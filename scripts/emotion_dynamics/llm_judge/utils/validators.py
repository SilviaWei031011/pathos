"""JSON parse + range/key validation for VAD and Ekman7 judge outputs.

Validates JSON structure, expected keys, and [0, 1] value ranges for both
tasks before a response is accepted into the ledger.
"""
from __future__ import annotations

import json
import re
from typing import Dict


class ValidationError(Exception):
    """Raised when a judge response cannot be parsed into the expected schema."""


_EXPECTED_KEYS: Dict[str, set] = {
    "vad": {"valence", "arousal", "dominance"},
    "ekman7": {"anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"},
}


# Matches an opening ```json or ``` fence at start of string, and a closing ``` at end.
_FENCE_OPEN_RE = re.compile(r"^```(?:json)?\s*", flags=re.IGNORECASE)
_FENCE_CLOSE_RE = re.compile(r"\s*```\s*$")


def strip_markdown_fence(s: str) -> str:
    """Remove a leading ```json / ``` and trailing ``` if present (Sonnet often wraps)."""
    s = s.strip()
    s = _FENCE_OPEN_RE.sub("", s)
    s = _FENCE_CLOSE_RE.sub("", s)
    return s.strip()


def parse_and_validate(output_text: str, task_id: str) -> Dict[str, float]:
    """Parse a judge response into a {key: float in [0, 1]} dict.

    Raises ValidationError on any failure. Returns a new dict with float-cast values.
    """
    if task_id not in _EXPECTED_KEYS:
        raise ValidationError(f"Unknown task_id: {task_id!r}")

    cleaned = strip_markdown_fence(output_text)

    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValidationError(
            f"JSON decode failure: {e}; raw[:200]={output_text[:200]!r}"
        )

    if not isinstance(result, dict):
        raise ValidationError(
            f"Top-level JSON is not an object: {type(result).__name__}; raw[:200]={cleaned[:200]!r}"
        )

    expected = _EXPECTED_KEYS[task_id]
    actual = set(result.keys())
    if actual != expected:
        missing = expected - actual
        extra = actual - expected
        raise ValidationError(
            f"Key mismatch for task {task_id!r}. missing={sorted(missing)}, extra={sorted(extra)}"
        )

    coerced: Dict[str, float] = {}
    for k, v in result.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValidationError(f"Value for {k!r} is not a real number: {v!r}")
        fv = float(v)
        if not (0.0 <= fv <= 1.0):
            raise ValidationError(f"Value for {k!r} out of [0, 1]: {fv}")
        coerced[k] = fv

    return coerced
