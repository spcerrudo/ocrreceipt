"""Tool schemas and implementations are documented like product behavior."""

from typing import Any


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "log_payment",
        "description": """
        Records a confirmed payment in Google Sheets and returns a cashier reply.

        REASONING: This tool exists because accepted payments need durable memory.
        The agent calls this only after validation passes so future duplicate
        checks can compare against the logged reference number.

        Call this when: amount matches, reference number is unique, timestamp is fresh.
        Do NOT call this when any validation failed.
        """,
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "reply_message": {"type": "string"},
            },
            "required": ["order_id", "reply_message"],
        },
    },
    {
        "name": "flag_transaction",
        "description": """
        Flags a payment for owner review and sends an alert with a specific reason.

        REASONING: This tool exists because not all invalid payments are the same.
        A short payment needs a different response than a duplicate screenshot
        attempt. The agent calls this instead of log_payment when validation
        fails, passing the specific reason so the owner receives context.

        Call this when: amount mismatch, duplicate reference number, stale timestamp,
        suspicious format.
        Do NOT call this for low OCR confidence alone; use request_clarification.
        """,
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {"type": "string"},
                "reply_message": {"type": "string"},
            },
            "required": ["reason", "reply_message"],
        },
    },
    {
        "name": "request_clarification",
        "description": """
        Asks the cashier or customer to confirm a field that OCR could not read.

        REASONING: This tool exists to keep human-in-the-loop review separate
        from fraud or validation flags. Unclear text is an information problem,
        not automatically a bad payment.

        Call this when: confidence verdict is LOW_CONFIDENCE or UNREADABLE and
        the missing field is needed for validation.
        Do NOT call this when the extracted data is clear but invalid.
        """,
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "field": {"type": "string"},
            },
            "required": ["question", "field"],
        },
    },
]


def log_payment(sheets_client: Any, transaction: dict[str, Any], reply_message: str) -> dict[str, Any]:
    sheets_client.append_payment(transaction, status="confirmed", reason="")
    return {"decision": "confirmed", "reply_message": reply_message}


def flag_transaction(
    sheets_client: Any, transaction: dict[str, Any], reason: str, reply_message: str
) -> dict[str, Any]:
    sheets_client.append_payment(transaction, status="flagged", reason=reason)
    return {"decision": "flagged", "reason": reason, "reply_message": reply_message}


def request_clarification(question: str, field: str) -> dict[str, Any]:
    return {
        "decision": "needs_clarification",
        "reason": f"low_confidence_{field}",
        "reply_message": question,
    }

