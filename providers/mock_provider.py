"""Deterministic provider used for local teaching runs without API keys."""

from datetime import datetime, time, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from boilerplate.config import get_settings
from providers.base import BaseProvider


class MockProvider(BaseProvider):
    name = "Mock Teaching Provider"
    tool_use_mode = "deterministic"
    vision_supported = True
    fallback_mode = "built-in sample JSON"

    def __init__(self, model: str = "teaching-mock-v1") -> None:
        self.model = model
        self.settings = get_settings()

    def decide_tool(self, context: dict[str, Any], tools: list[dict[str, Any]]) -> dict[str, Any]:
        fields = context["extracted_fields"]
        confidence = context["confidence"]
        expected_amount = float(context["expected_amount"])
        known_references = set(context["known_references"])

        if confidence["verdict"] in {"LOW_CONFIDENCE", "UNREADABLE"}:
            field = confidence["low_confidence_fields"][0] if confidence["low_confidence_fields"] else "receipt"
            return {
                "tool_name": "request_clarification",
                "reason": "low_ocr_confidence",
                "arguments": {"field": field, "question": confidence["hitl_message"]},
            }

        if (
            self.settings.enable_duplicate_check
            and fields["reference_number"]
            and fields["reference_number"] in known_references
        ):
            return {
                "tool_name": "flag_transaction",
                "reason": "duplicate_reference_number",
                "arguments": {
                    "reason": "duplicate_reference_number",
                    "reply_message": "This reference number was already used. Please verify the payment.",
                },
            }

        if abs(float(fields["amount"]) - expected_amount) > 0.009:
            delta = expected_amount - float(fields["amount"])
            return {
                "tool_name": "flag_transaction",
                "reason": "amount_mismatch",
                "arguments": {
                    "reason": "amount_mismatch",
                    "reply_message": f"Payment is PHP {delta:.2f} short. Please verify.",
                },
            }

        if self.settings.enable_timestamp_check and _is_stale_timestamp(
            fields.get("timestamp", ""),
            max_age_hours=self.settings.timestamp_freshness_hours,
            timezone_name=self.settings.app_timezone,
        ):
            return {
                "tool_name": "flag_transaction",
                "reason": "stale_timestamp",
                "arguments": {
                    "reason": "stale_timestamp",
                    "reply_message": "This payment timestamp is outside the allowed window.",
                },
            }

        return {
            "tool_name": "log_payment",
            "reason": "all_validations_passed",
            "arguments": {
                "order_id": context["order_id"],
                "reply_message": f"Payment confirmed for order {context['order_id']}.",
            },
        }

    def vision_extract_receipt(self, image_bytes: bytes, filename: str) -> dict[str, Any]:
        if self.settings.vision_fallback_mode == "off":
            return {"fields": {}, "field_confidences": {}}
        stem = filename.lower()
        if "handwritten" in stem:
            return {
                "fields": {
                    "reference_number": "HW-20240601-8899",
                    "amount": 500.0,
                    "sender_name": "Maria Santos",
                    "timestamp": "2026-06-03T12:15:00+08:00",
                    "source": "Bank Transfer",
                },
                "field_confidences": {
                    "reference_number": 0.62,
                    "amount": 0.84,
                    "sender_name": 0.82,
                    "timestamp": 0.87,
                    "source": 0.8,
                },
            }
        return {"fields": {}, "field_confidences": {}}


def _is_stale_timestamp(timestamp_text: str, max_age_hours: int, timezone_name: str) -> bool:
    timestamp = _parse_receipt_timestamp(timestamp_text, timezone_name)
    if timestamp is None:
        return True
    now = datetime.now(timezone.utc).astimezone(timestamp.tzinfo or ZoneInfo(timezone_name))
    return abs((now - timestamp).total_seconds()) > 60 * 60 * max_age_hours


def _parse_receipt_timestamp(timestamp_text: str, timezone_name: str) -> Optional[datetime]:
    text = (timestamp_text or "").strip()
    if not text:
        return None

    local_tz = ZoneInfo(timezone_name)
    normalized = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
        return _with_timezone(parsed, local_tz)
    except ValueError:
        pass

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%B %d, %Y %I:%M %p",
        "%b %d, %Y %I:%M %p",
        "%d %B %Y %H:%M",
        "%d %b %Y %H:%M",
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
    ]
    for date_format in formats:
        try:
            parsed = datetime.strptime(text, date_format)
            if parsed.time() == time(0, 0) and "%H" not in date_format and "%I" not in date_format:
                parsed = datetime.combine(parsed.date(), datetime.now(local_tz).time())
            return parsed.replace(tzinfo=local_tz)
        except ValueError:
            continue
    return None


def _with_timezone(timestamp: datetime, timezone_value: ZoneInfo) -> datetime:
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=timezone_value)
    return timestamp.astimezone(timezone_value)
