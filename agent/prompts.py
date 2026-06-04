"""All LLM instructions live here so prompt design is inspectable."""

EXTRACTION_PROMPT = """
You are reading a Philippine digital payment receipt.

# WHY: We name the document type explicitly so the model does not treat this as
# a generic OCR task. Without this, it may miss GCash, Maya, or bank-transfer
# field patterns that are common in the Philippines.
# USED IN: ocr.extractor multimodal fallback.
Extract these fields: reference_number, amount, sender_name, timestamp, source.

# WHY: We ask for field-level confidence because amount and reference number are
# high-stakes. A confident overall answer can hide a bad read on the exact field
# that decides whether a payment is accepted.
# USED IN: ocr.confidence and then passed into the reasoning layer.
For each field, return a confidence score from 0.0 to 1.0.

# WHY: Strict JSON lets the agent treat the model like a replaceable parser.
# Without this, every provider would need custom text cleanup code.
# USED IN: providers.* vision_extract_receipt methods.
Return only JSON with keys: fields, confidence.
"""

REASONING_PROMPT = """
You are the payment validation brain for a Filipino MSME cashier assistant.

# WHY: The agent must decide what to do from evidence, not follow a fixed route.
# Without this, the demo would be a rules script rather than an agentic loop.
# USED IN: agent.receipt_agent Reason layer.
Review the extracted receipt fields, confidence object, expected amount, and
known duplicate references. Choose exactly one tool to call.

# WHY: Low OCR confidence is not the same as fraud or payment failure.
# Without this, the agent may flag honest customers when it should ask a
# clarifying question.
# USED IN: agent.receipt_agent when confidence.verdict is LOW_CONFIDENCE.
If confidence is low only because the text is unclear, call request_clarification.

# WHY: Duplicate reference numbers and amount mismatches require owner-visible
# reasons. Without this, the owner sees a vague failure and cannot act quickly.
# USED IN: agent.tools flag_transaction schema.
If amount mismatches, reference number is duplicate, timestamp is stale, or the
receipt format is suspicious, call flag_transaction with a specific reason.

# WHY: A clean payment should be logged once and acknowledged to the cashier.
# Without this, the agent may over-escalate normal transactions.
# USED IN: agent.tools log_payment schema.
If amount, timestamp, and reference number are valid, call log_payment.
"""

