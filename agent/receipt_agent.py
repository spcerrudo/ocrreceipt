"""The Sense -> Reason -> Act loop for the receipt processor."""

import logging
from typing import Any

from agent.tools import TOOL_SCHEMAS, flag_transaction, log_payment, request_clarification

logger = logging.getLogger(__name__)


class ReceiptAgent:
    def __init__(self, extractor, provider, sheets_client) -> None:
        self.extractor = extractor
        self.provider = provider
        self.sheets_client = sheets_client

    def process(self, image_bytes: bytes, filename: str, expected_amount: float, order_id: str) -> dict[str, Any]:
        trace: list[str] = []

        # -- SENSE LAYER -------------------------------------------------------
        # What the agent receives and reads. No decisions are made here.
        # If this layer fails, we escalate immediately; we cannot reason on bad input.
        extraction = self.extractor.extract(image_bytes, filename)
        fields = extraction["fields"]
        confidence = extraction["confidence"]
        self._trace(
            trace,
            f"[AGENT] Step: ocr_extraction       | Result: success      | Confidence: {confidence['composite']:.2f}",
        )
        if extraction["fallback_used"]:
            self._trace(
                trace,
                f"[AGENT] Step: multimodal_fallback | Result: used         | Reason: {extraction['fallback_reason']}",
            )
        elif extraction.get("fallback_attempted"):
            self._trace(
                trace,
                f"[AGENT] Step: multimodal_fallback | Result: failed       | Reason: {extraction['fallback_reason']} | Error: {extraction.get('fallback_error', '')}",
            )

        # -- REASON LAYER ------------------------------------------------------
        # The LLM evaluates extracted fields and decides which tool to call.
        # This is the only place where judgment happens. Tools execute, they do not decide.
        known_references = self.sheets_client.known_references()
        duplicate_result = "duplicate" if fields.get("reference_number") in known_references else "clean"
        self._trace(
            trace,
            f"[AGENT] Step: duplicate_check      | Result: {duplicate_result:<12} | Ref: {fields.get('reference_number', '')} | Memory: {self.sheets_client.connectivity_status()}",
        )
        if getattr(self.sheets_client, "last_error", ""):
            self._trace(
                trace,
                f"[AGENT] Step: memory_warning       | Result: sheets_unavailable | Error: {self.sheets_client.last_error}",
            )

        amount_result = "match" if abs(float(fields.get("amount", 0)) - expected_amount) <= 0.009 else "mismatch"
        self._trace(
            trace,
            f"[AGENT] Step: amount_validation    | Result: {amount_result:<12} | Expected: {expected_amount:.2f} | Got: {float(fields.get('amount', 0)):.2f}",
        )

        context = {
            "order_id": order_id,
            "expected_amount": expected_amount,
            "extracted_fields": fields,
            "confidence": confidence,
            "known_references": known_references,
        }
        tool_decision = self.provider.decide_tool(context, TOOL_SCHEMAS)
        self._trace(
            trace,
            f"[AGENT] Step: tool_called          | Tool: {tool_decision['tool_name']} | Reason: {tool_decision['reason']}",
        )

        # -- ACT LAYER ---------------------------------------------------------
        # Tool execution based on LLM decision. Each tool has one job.
        # The agent does not inspect tool results to make further decisions here;
        # that would belong in a new reasoning step, not this one.
        transaction = {
            "order_id": order_id,
            "expected_amount": expected_amount,
            "extracted_fields": fields,
            "confidence": confidence,
        }
        result = self._execute_tool(tool_decision, transaction)
        self._trace(
            trace,
            f"[AGENT] Step: response_sent        | Message: \"{result['reply_message']}\"",
        )

        return {
            **result,
            "decision_trace": trace,
            "extracted_fields": fields,
            "confidence_scores": confidence,
            "ocr": {
                "engine": extraction["ocr_engine"],
                "fallback_used": extraction["fallback_used"],
                "fallback_attempted": extraction.get("fallback_attempted", False),
                "fallback_status": extraction.get("fallback_status", "not_attempted"),
                "fallback_error": extraction.get("fallback_error", ""),
                "fallback_reason": extraction["fallback_reason"],
            },
        }

    def _execute_tool(self, tool_decision: dict[str, Any], transaction: dict[str, Any]) -> dict[str, Any]:
        name = tool_decision["tool_name"]
        args = tool_decision["arguments"]
        if name == "log_payment":
            return log_payment(self.sheets_client, transaction, args["reply_message"])
        if name == "flag_transaction":
            return flag_transaction(
                self.sheets_client, transaction, args["reason"], args["reply_message"]
            )
        if name == "request_clarification":
            return request_clarification(args["question"], args["field"])
        return {
            "decision": "flagged",
            "reason": "unknown_tool",
            "reply_message": "The agent could not choose a valid action.",
        }

    def _trace(self, trace: list[str], message: str) -> None:
        logger.info(message)
        trace.append(message)
