# Explainable Philippine Receipt Agent

This project is a teaching artifact for Filipino MSMEs. A cashier uploads or sends a GCash, Maya, or bank-transfer receipt, and the system reads it, extracts payment fields, validates the transaction, writes the result to memory or Google Sheets, and shows a human-readable decision trace.

The goal is explainability. A Python-literate audience should be able to see where sensing ends, where reasoning begins, and where actions happen.

For external service setup, see [docs/API_SETUP.md](docs/API_SETUP.md).

## Run It

```bash
conda create -n ocrreceipt python=3.11 -y
conda activate ocrreceipt
pip install -e .
uvicorn main:app --reload
```

Open the GUI:

```text
http://127.0.0.1:8000/
```

The GUI shows the receipt preview, raw OCR text, parsed fields, Bedrock vision fallback status, final decision, confidence scores, decision trace, and daily summary.

## Endpoints

```text
GET  /health
GET  /summary
POST /ocr-preview
POST /process
POST /telegram/webhook
GET  /telegram/set-webhook
```

## Architecture

```text
GUI, API, or Telegram upload
   |
   v
main.py
   |
   v
agent/receipt_agent.py
   |-- Sense  -> ocr/extractor.py + ocr/confidence.py
   |-- Reason -> providers/mock_provider.py decision rules
   |-- Act    -> agent/tools.py + sheets/client.py
   |
   v
decision + reply + trace + sheet row
```

Sense reads the receipt. It uses sample fixtures for known demo files, PaddleOCR for real uploads, and Bedrock vision fallback when OCR is unreadable.

Reason decides what to do. Today that logic is deterministic and lives in `providers/mock_provider.py`. `BedrockProvider` performs vision extraction but still inherits the same validation rules.

Act executes one tool: `log_payment`, `flag_transaction`, or `request_clarification`. These are defined in `agent/tools.py`.

## Runtime Modes

`.env` controls what is teaching/mock versus functional:

```text
OCR_MODE=auto
VISION_FALLBACK_MODE=provider
MEMORY_MODE=google_sheets
DECISION_MODE=rules
```

`OCR_MODE=auto` uses sample fixtures for known demo filenames and PaddleOCR for real uploads. `OCR_MODE=mock` uses fixtures only. `OCR_MODE=paddle` forces local PaddleOCR.

`VISION_FALLBACK_MODE=provider` uses the active provider, such as Bedrock, when OCR is unreadable. `VISION_FALLBACK_MODE=mock` uses deterministic sample fallback. `VISION_FALLBACK_MODE=off` disables vision fallback.

`MEMORY_MODE=memory` stores rows in memory only. `MEMORY_MODE=google_sheets` reads duplicate references from Google Sheets and appends confirmed or flagged transactions to the configured worksheet.

`DECISION_MODE=rules` uses deterministic validation. `DECISION_MODE=llm` is reserved for future provider-native tool-choice reasoning.

Check active modes:

```text
http://127.0.0.1:8000/health
```

## Validation

Validation rules live in `providers/mock_provider.py`.

Important `.env` switches:

```text
APP_TIMEZONE=Asia/Manila
TIMESTAMP_FRESHNESS_HOURS=24
ENABLE_TIMESTAMP_CHECK=true
ENABLE_DUPLICATE_CHECK=true
SEED_DUPLICATE_REFERENCE=GC-DUPLICATE-0001
```

`TIMESTAMP_FRESHNESS_HOURS` controls stale receipt detection. `ENABLE_TIMESTAMP_CHECK=false` disables timestamp freshness checks. `ENABLE_DUPLICATE_CHECK=false` disables duplicate reference validation. In Google Sheets mode, duplicates come from existing sheet rows.

Tool descriptions and tool actions live in `agent/tools.py`. Change `flag_transaction` there if you want different flagged-row behavior or wording.

## Sample Cases

Clean GCash payment:

```bash
curl -X POST http://127.0.0.1:8000/process -F "image=@samples/gcash_valid.jpg" -F "expected_amount=500" -F "order_id=order-001"
```

Maya wrong amount:

```bash
curl -X POST http://127.0.0.1:8000/process -F "image=@samples/maya_wrong_amount.jpg" -F "expected_amount=500" -F "order_id=order-002"
```

Duplicate GCash reference:

```bash
curl -X POST http://127.0.0.1:8000/process -F "image=@samples/duplicate_gcash.jpg" -F "expected_amount=500" -F "order_id=order-003"
```

Low-confidence handwritten receipt:

```bash
curl -X POST http://127.0.0.1:8000/process -F "image=@samples/handwritten_receipt.jpg" -F "expected_amount=500" -F "order_id=order-004"
```

## Reading The Trace

Every `/process` response includes a decision trace:

```text
[AGENT] Step: ocr_extraction       | Result: success      | Confidence: 0.94
[AGENT] Step: duplicate_check      | Result: clean        | Ref: GC-20260603-1234 | Memory: google_sheets_connected
[AGENT] Step: amount_validation    | Result: match        | Expected: 500.00 | Got: 500.00
[AGENT] Step: tool_called          | Tool: log_payment | Reason: all_validations_passed
[AGENT] Step: response_sent        | Message: "Payment confirmed for order order-001."
```

If Sheets is unavailable, the trace includes a memory warning. If Bedrock fallback fails, the OCR preview and final response include fallback status and error details.

## Troubleshooting

If OCR raw text is empty, PaddleOCR did not read the screenshot. Check the GUI's OCR preview. If `VISION_FALLBACK_MODE=provider`, Bedrock should attempt extraction.

If Sheets does not update, check `/health`. Common causes are missing `gspread`, wrong `GOOGLE_SERVICE_ACCOUNT_JSON`, not sharing the Sheet with the service account `client_email`, or using the wrong worksheet name.

If a receipt from today is flagged stale, inspect the extracted timestamp in the GUI. You can raise `TIMESTAMP_FRESHNESS_HOURS` or temporarily set `ENABLE_TIMESTAMP_CHECK=false`.

For Bedrock, Google Sheets, Gemini, and Telegram setup details, see [docs/API_SETUP.md](docs/API_SETUP.md).

## What To Read First

1. `agent/receipt_agent.py` for the Sense -> Reason -> Act loop.
2. `ocr/extractor.py` for PaddleOCR and Bedrock fallback.
3. `ocr/confidence.py` for confidence scoring.
4. `providers/mock_provider.py` for validation rules.
5. `agent/tools.py` for tool definitions and tool actions.
6. `sheets/client.py` for in-memory versus Google Sheets logging.
7. `providers/bedrock_provider.py` for Bedrock vision extraction.
8. `integrations/telegram_bot.py` for chat ingestion.
9. `boilerplate/config.py` for `.env` loading.

