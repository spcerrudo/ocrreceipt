"""Confidence scoring is first-class evidence for the reasoning layer."""

from typing import Any

FIELD_LOW_CONFIDENCE_THRESHOLD = 0.70
UNREADABLE_THRESHOLD = 0.35


def score_extraction(fields: dict[str, Any], field_confidences: dict[str, float]) -> dict[str, Any]:
    expected_fields = ["amount", "reference_number", "sender_name", "timestamp", "source"]
    normalized = {field: float(field_confidences.get(field, 0.0)) for field in expected_fields}
    composite = round(sum(normalized.values()) / len(normalized), 2)
    low_fields = [
        field for field, score in normalized.items() if score < FIELD_LOW_CONFIDENCE_THRESHOLD
    ]

    if composite < UNREADABLE_THRESHOLD or not fields:
        verdict = "UNREADABLE"
    elif low_fields:
        verdict = "LOW_CONFIDENCE"
    else:
        verdict = "CLEAN"

    return {
        "fields": normalized,
        "composite": composite,
        "verdict": verdict,
        "low_confidence_fields": low_fields,
        "hitl_message": _build_hitl_message(fields, low_fields),
    }


def _build_hitl_message(fields: dict[str, Any], low_fields: list[str]) -> str:
    if not low_fields:
        return ""
    field = low_fields[0]
    if field == "reference_number" and fields.get("reference_number"):
        suffix = str(fields["reference_number"])[-4:]
        return f"I could not read the reference number clearly. Can you confirm it ends in {suffix}?"
    return f"I could not read the {field.replace('_', ' ')} clearly. Can you confirm it?"

