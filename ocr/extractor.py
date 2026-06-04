"""Primary OCR path plus explicit multimodal fallback decision."""

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from boilerplate.config import get_settings
from ocr.confidence import score_extraction

CONFIDENCE_THRESHOLD = 0.75
CRITICAL_FIELD_THRESHOLD = 0.60
CRITICAL_FIELDS = ["amount", "reference_number"]
MULTIMODAL_FALLBACK_ENABLED = True


class ReceiptExtractor:
    def __init__(self, provider) -> None:
        self.provider = provider
        self.settings = get_settings()
        self._paddleocr = None

    def extract(self, image_bytes: bytes, filename: str) -> dict[str, Any]:
        primary = self._extract_with_paddleocr(image_bytes, filename)
        confidence = score_extraction(primary["fields"], primary["field_confidences"])
        use_fallback, fallback_reason = _should_use_multimodal_fallback(confidence)

        if use_fallback and self._fallback_enabled():
            fallback = self.provider.vision_extract_receipt(image_bytes, filename)
            if fallback.get("fields"):
                confidence = score_extraction(
                    fallback["fields"], fallback["field_confidences"]
                )
                return {
                    "fields": fallback["fields"],
                    "confidence": confidence,
                    "ocr_engine": "multimodal_llm",
                    "fallback_used": True,
                    "fallback_attempted": True,
                    "fallback_status": fallback.get("provider_status", "success"),
                    "fallback_error": fallback.get("provider_error", ""),
                    "fallback_reason": fallback_reason,
                }

        return {
            "fields": primary["fields"],
            "confidence": confidence,
            "ocr_engine": "paddleocr",
            "fallback_used": False,
            "fallback_attempted": use_fallback and self._fallback_enabled(),
            "fallback_status": fallback.get("provider_status", "not_attempted") if "fallback" in locals() else "not_attempted",
            "fallback_error": fallback.get("provider_error", "") if "fallback" in locals() else "",
            "fallback_reason": fallback_reason if use_fallback else "",
        }

    def preview_text(self, image_bytes: bytes, filename: str) -> dict[str, Any]:
        sample = self._extract_sample(filename)
        if sample["fields"] and self.settings.ocr_mode in {"auto", "mock"}:
            confidence = score_extraction(sample["fields"], sample["field_confidences"])
            raw_text = _fields_to_text(sample["fields"])
            return {
                "ocr_engine": "sample_fixture",
                "raw_text": raw_text,
                "raw_lines": [
                    {"text": line, "confidence": 1.0} for line in raw_text.splitlines()
                ],
                "parsed_fields": sample["fields"],
                "confidence_scores": confidence,
            }

        ocr_lines = self._read_with_paddleocr(image_bytes)
        parsed = (
            _parse_philippine_receipt_text(ocr_lines)
            if ocr_lines
            else {"fields": {}, "field_confidences": {}}
        )
        confidence = score_extraction(parsed["fields"], parsed["field_confidences"])
        preview = {
            "ocr_engine": "paddleocr",
            "raw_text": "\n".join(line["text"] for line in ocr_lines),
            "raw_lines": ocr_lines,
            "parsed_fields": parsed["fields"],
            "confidence_scores": confidence,
            "fallback_used": False,
            "fallback_status": "not_attempted",
            "fallback_error": "",
            "fallback_reason": "",
            "fallback_fields": {},
            "fallback_confidence_scores": {},
            "fallback_raw_response_text": "",
        }
        use_fallback, fallback_reason = _should_use_multimodal_fallback(confidence)
        if use_fallback and self._fallback_enabled():
            fallback = self.provider.vision_extract_receipt(image_bytes, filename)
            preview.update(
                {
                    "fallback_status": fallback.get("provider_status", "unknown"),
                    "fallback_error": fallback.get("provider_error", ""),
                    "fallback_reason": fallback_reason,
                    "fallback_raw_response_text": fallback.get("raw_response_text", ""),
                }
            )
            if fallback.get("fields"):
                fallback_confidence = score_extraction(
                    fallback["fields"], fallback["field_confidences"]
                )
                preview.update(
                    {
                        "fallback_used": True,
                        "fallback_reason": fallback_reason,
                        "fallback_fields": fallback["fields"],
                        "fallback_confidence_scores": fallback_confidence,
                    }
                )
        return preview

    def _extract_with_paddleocr(self, image_bytes: bytes, filename: str) -> dict[str, Any]:
        sample = self._extract_sample(filename)
        if sample["fields"] and self.settings.ocr_mode in {"auto", "mock"}:
            return sample

        if self.settings.ocr_mode == "mock":
            return {"fields": {}, "field_confidences": {}}

        ocr_lines = self._read_with_paddleocr(image_bytes)
        if not ocr_lines:
            return {"fields": {}, "field_confidences": {}}

        return _parse_philippine_receipt_text(ocr_lines)

    def mode_status(self) -> dict[str, Any]:
        return {
            "ocr_mode": self.settings.ocr_mode,
            "vision_fallback_mode": self.settings.vision_fallback_mode,
            "multimodal_fallback_enabled": self.settings.multimodal_fallback_enabled,
        }

    def _fallback_enabled(self) -> bool:
        return (
            self.settings.multimodal_fallback_enabled
            and self.settings.vision_fallback_mode != "off"
        )

    def _extract_sample(self, filename: str) -> dict[str, Any]:
        stem = Path(filename).stem.lower()
        samples = {
            "gcash_valid": {
                "fields": {
                    "reference_number": "GC-20260603-1234",
                    "amount": 500.0,
                    "sender_name": "Juan Dela Cruz",
                    "timestamp": "2026-06-03T12:00:00+08:00",
                    "source": "GCash",
                },
                "field_confidences": {
                    "reference_number": 0.94,
                    "amount": 0.96,
                    "sender_name": 0.91,
                    "timestamp": 0.93,
                    "source": 0.95,
                },
            },
            "maya_wrong_amount": {
                "fields": {
                    "reference_number": "MY-20260603-4455",
                    "amount": 450.0,
                    "sender_name": "Ana Reyes",
                    "timestamp": "2026-06-03T12:05:00+08:00",
                    "source": "Maya",
                },
                "field_confidences": {
                    "reference_number": 0.92,
                    "amount": 0.95,
                    "sender_name": 0.9,
                    "timestamp": 0.92,
                    "source": 0.94,
                },
            },
            "duplicate_gcash": {
                "fields": {
                    "reference_number": "GC-DUPLICATE-0001",
                    "amount": 500.0,
                    "sender_name": "Carlos Lim",
                    "timestamp": "2026-06-03T12:10:00+08:00",
                    "source": "GCash",
                },
                "field_confidences": {
                    "reference_number": 0.93,
                    "amount": 0.96,
                    "sender_name": 0.91,
                    "timestamp": 0.92,
                    "source": 0.95,
                },
            },
            "handwritten_receipt": {
                "fields": {
                    "reference_number": "HW-20260603-88??",
                    "amount": 500.0,
                    "sender_name": "Maria Santos",
                    "timestamp": "2026-06-03T12:15:00+08:00",
                    "source": "Bank Transfer",
                },
                "field_confidences": {
                    "reference_number": 0.42,
                    "amount": 0.81,
                    "sender_name": 0.63,
                    "timestamp": 0.78,
                    "source": 0.68,
                },
            },
        }
        return samples.get(stem, {"fields": {}, "field_confidences": {}})

    def _read_with_paddleocr(self, image_bytes: bytes) -> list[dict[str, Any]]:
        _configure_paddle_runtime()
        try:
            from paddleocr import PaddleOCR
        except ImportError:
            return []

        if self._paddleocr is None:
            self._paddleocr = _create_paddleocr_reader()

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as image_file:
            image_file.write(image_bytes)
            image_path = image_file.name

        try:
            raw_result = _run_paddleocr(self._paddleocr, image_path)
        except Exception:
            # OCR is the Sense layer. If the local OCR engine fails, return no
            # lines so confidence scoring can trigger clarification/fallback
            # instead of letting an infrastructure error crash the API.
            return []
        finally:
            Path(image_path).unlink(missing_ok=True)

        return _normalize_paddleocr_lines(raw_result)


def _parse_philippine_receipt_text(ocr_lines: list[dict[str, Any]]) -> dict[str, Any]:
    full_text = "\n".join(line["text"] for line in ocr_lines)
    lower_text = full_text.lower()
    fields = {
        "reference_number": _extract_reference_number(full_text),
        "amount": _extract_amount(full_text),
        "sender_name": _extract_sender_name(full_text),
        "timestamp": _extract_timestamp(full_text),
        "source": _extract_source(lower_text),
    }
    field_confidences = {
        "reference_number": _confidence_for_value(fields["reference_number"], ocr_lines),
        "amount": _confidence_for_value(str(fields["amount"]), ocr_lines) if fields["amount"] else 0.0,
        "sender_name": _confidence_for_value(fields["sender_name"], ocr_lines),
        "timestamp": _confidence_for_value(fields["timestamp"], ocr_lines),
        "source": 0.88 if fields["source"] else 0.0,
    }
    return {"fields": fields, "field_confidences": field_confidences}


def _extract_reference_number(text: str) -> str:
    labeled_patterns = [
        r"(?:ref(?:erence)?(?:\s*no\.?|\s*number)?|transaction\s*id|trace\s*no\.?)\s*[:#]?\s*([A-Z0-9][A-Z0-9\-]{5,})",
        r"\b([A-Z]{2,4}[- ]?\d{6,}[- ]?\d{2,})\b",
        r"\b(\d{10,})\b",
    ]
    for pattern in labeled_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return _clean_token(match.group(1))
    return ""


def _extract_amount(text: str) -> float:
    amount_patterns = [
        r"(?:amount|sent|paid|total)\s*[:\-]?\s*(?:php|p|₱)?\s*([0-9,]+(?:\.\d{1,2})?)",
        r"(?:php|p|₱)\s*([0-9,]+(?:\.\d{1,2})?)",
    ]
    for pattern in amount_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return float(match.group(1).replace(",", ""))
    return 0.0


def _extract_sender_name(text: str) -> str:
    sender_patterns = [
        r"(?:from|sender|sent by|paid by)\s*[:\-]?\s*([A-Z][A-Za-z .'-]{2,})",
        r"(?:name)\s*[:\-]?\s*([A-Z][A-Za-z .'-]{2,})",
    ]
    for pattern in sender_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return ""


def _extract_timestamp(text: str) -> str:
    date_patterns = [
        r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)",
        r"(\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\s+\d{1,2}:\d{2}(?::\d{2})?)",
        r"(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\s+\d{1,2}:\d{2}(?::\d{2})?)",
    ]
    for pattern in date_patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).strip()
    return ""


def _extract_source(lower_text: str) -> str:
    if "gcash" in lower_text:
        return "GCash"
    if "maya" in lower_text or "paymaya" in lower_text:
        return "Maya"
    if "bank" in lower_text or "instapay" in lower_text or "pesonet" in lower_text:
        return "Bank Transfer"
    return ""


def _confidence_for_value(value: str, ocr_lines: list[dict[str, Any]]) -> float:
    if not value:
        return 0.0
    normalized_value = _clean_token(value).lower()
    matching_scores = [
        line["confidence"]
        for line in ocr_lines
        if normalized_value in _clean_token(line["text"]).lower()
        or _clean_token(line["text"]).lower() in normalized_value
    ]
    if not matching_scores:
        return 0.55
    return round(max(matching_scores), 2)


def _clean_token(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9\-]", "", value).strip("-")


def _fields_to_text(fields: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"Reference: {fields.get('reference_number', '')}",
            f"Amount: {fields.get('amount', '')}",
            f"Sender: {fields.get('sender_name', '')}",
            f"Timestamp: {fields.get('timestamp', '')}",
            f"Source: {fields.get('source', '')}",
        ]
    )


def _normalize_paddleocr_lines(raw_result: Any) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    for block in raw_result or []:
        if isinstance(block, dict):
            texts = block.get("rec_texts") or block.get("texts") or []
            scores = block.get("rec_scores") or block.get("scores") or []
            for index, text in enumerate(texts):
                score = scores[index] if index < len(scores) else 0.0
                lines.append({"text": str(text), "confidence": float(score)})
            continue

        for item in block or []:
            if isinstance(item, dict):
                text = item.get("text") or item.get("rec_text") or ""
                score = item.get("confidence") or item.get("score") or 0.0
                if text:
                    lines.append({"text": str(text), "confidence": float(score)})
                continue

            if isinstance(item, (list, tuple)) and len(item) >= 2:
                text_and_score = item[1]
                if isinstance(text_and_score, (list, tuple)) and len(text_and_score) >= 2:
                    text, confidence = text_and_score[:2]
                    lines.append({"text": str(text), "confidence": float(confidence)})
    return lines


def _create_paddleocr_reader():
    _configure_paddle_runtime()
    from paddleocr import PaddleOCR

    # PaddleOCR has changed constructor argument names across releases.
    # Try the quiet/angle-aware variants first, then fall back to the smallest
    # stable call so a package upgrade does not break the teaching app.
    for kwargs in (
        {"use_angle_cls": True, "lang": "en", "show_log": False},
        {"use_angle_cls": True, "lang": "en"},
        {"lang": "en"},
    ):
        try:
            return PaddleOCR(**kwargs)
        except ValueError as error:
            if "Unknown argument" not in str(error):
                raise
    return PaddleOCR()


def _configure_paddle_runtime() -> None:
    # Some Paddle/PaddleOCR combinations on Windows fail in the PIR/oneDNN
    # executor path. These flags must be set before Paddle is imported.
    os.environ.setdefault("FLAGS_enable_pir_api", "0")
    os.environ.setdefault("FLAGS_use_mkldnn", "0")
    os.environ.setdefault("FLAGS_enable_mkldnn", "0")


def _run_paddleocr(reader, image_path: str):
    # PaddleOCR call signatures also changed across releases. Some versions
    # accept cls=True on ocr(); newer pipeline versions reject it and only need
    # the image path.
    for call in (
        lambda: reader.ocr(image_path, cls=True),
        lambda: reader.ocr(image_path),
        lambda: reader.predict(image_path),
    ):
        try:
            return call()
        except TypeError as error:
            if "unexpected keyword argument" not in str(error):
                raise
    return []


def _should_use_multimodal_fallback(confidence: dict[str, Any]) -> tuple[bool, str]:
    if not MULTIMODAL_FALLBACK_ENABLED:
        return False, "multimodal fallback disabled"
    if confidence["verdict"] == "UNREADABLE":
        return True, "confidence verdict is UNREADABLE"
    if confidence["composite"] < CONFIDENCE_THRESHOLD:
        return True, f"composite confidence below {CONFIDENCE_THRESHOLD}"
    for field in CRITICAL_FIELDS:
        if confidence["fields"].get(field, 0.0) < CRITICAL_FIELD_THRESHOLD:
            return True, f"critical field {field} below {CRITICAL_FIELD_THRESHOLD}"
    return False, "primary OCR confidence accepted"
