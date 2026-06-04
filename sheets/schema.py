"""Sheet columns and row conversion are named in one place."""

from datetime import datetime
from typing import Any

COLUMNS = [
    "logged_at",
    "order_id",
    "status",
    "reason",
    "reference_number",
    "amount",
    "sender_name",
    "timestamp",
    "source",
]


def to_row(transaction: dict[str, Any], status: str, reason: str) -> dict[str, Any]:
    fields = transaction["extracted_fields"]
    return {
        "logged_at": datetime.now().isoformat(timespec="seconds"),
        "order_id": transaction["order_id"],
        "status": status,
        "reason": reason,
        "reference_number": fields.get("reference_number", ""),
        "amount": fields.get("amount", ""),
        "sender_name": fields.get("sender_name", ""),
        "timestamp": fields.get("timestamp", ""),
        "source": fields.get("source", ""),
    }

