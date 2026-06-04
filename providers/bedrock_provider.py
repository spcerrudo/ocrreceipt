"""Amazon Bedrock adapter for multimodal receipt extraction."""

import base64
import json
from pathlib import Path
from typing import Any

from agent.prompts import EXTRACTION_PROMPT
from boilerplate.config import get_settings
from providers.mock_provider import MockProvider


class BedrockProvider(MockProvider):
    name = "Amazon Bedrock"
    tool_use_mode = "native-or-adapter"
    vision_supported = True
    fallback_mode = "prompt-based JSON if tool call fails"

    def __init__(self, model: str) -> None:
        super().__init__(model)
        self.settings = get_settings()
        self._client = None

    def vision_extract_receipt(self, image_bytes: bytes, filename: str) -> dict[str, Any]:
        if self.settings.vision_fallback_mode == "off":
            return {
                "fields": {},
                "field_confidences": {},
                "provider_status": "disabled",
                "provider_error": "",
                "raw_response_text": "",
            }
        if self.settings.vision_fallback_mode == "mock":
            return super().vision_extract_receipt(image_bytes, filename)
        try:
            client = self._bedrock_client()
            response = client.invoke_model(
                modelId=self.model,
                body=json.dumps(_build_anthropic_vision_body(image_bytes, filename)),
                contentType="application/json",
                accept="application/json",
            )
            payload = json.loads(response["body"].read())
            text = _extract_text_from_bedrock_response(payload)
            extracted = _parse_extraction_json(text)
            return {
                **extracted,
                "provider_status": "success",
                "provider_error": "",
                "raw_response_text": text,
            }
        except Exception as error:
            # Fallback must never crash the agent. If Bedrock is unavailable,
            # the confidence layer will keep the transaction in HITL review.
            return {
                "fields": {},
                "field_confidences": {},
                "provider_status": "failed",
                "provider_error": f"{type(error).__name__}: {error}",
                "raw_response_text": "",
            }

    def _bedrock_client(self):
        if self._client is not None:
            return self._client

        import boto3

        kwargs: dict[str, Any] = {"region_name": self.settings.aws_region}
        if self.settings.aws_access_key_id and self.settings.aws_secret_access_key:
            kwargs["aws_access_key_id"] = self.settings.aws_access_key_id
            kwargs["aws_secret_access_key"] = self.settings.aws_secret_access_key
        if self.settings.aws_session_token:
            kwargs["aws_session_token"] = self.settings.aws_session_token

        self._client = boto3.client("bedrock-runtime", **kwargs)
        return self._client


def _build_anthropic_vision_body(image_bytes: bytes, filename: str) -> dict[str, Any]:
    media_type = _media_type_for(filename)
    prompt = f"""{EXTRACTION_PROMPT}

Return this exact JSON shape:
{{
  "fields": {{
    "reference_number": "string or empty string",
    "amount": 0.0,
    "sender_name": "string or empty string",
    "timestamp": "string or empty string",
    "source": "GCash, Maya, Bank Transfer, or empty string"
  }},
  "field_confidences": {{
    "reference_number": 0.0,
    "amount": 0.0,
    "sender_name": 0.0,
    "timestamp": 0.0,
    "source": 0.0
  }}
}}
"""
    return {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 1000,
        "temperature": 0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        },
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }


def _media_type_for(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "image/jpeg"


def _extract_text_from_bedrock_response(payload: dict[str, Any]) -> str:
    parts = payload.get("content", [])
    return "\n".join(part.get("text", "") for part in parts if part.get("type") == "text")


def _parse_extraction_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.removeprefix("json").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end >= start:
        cleaned = cleaned[start : end + 1]

    data = json.loads(cleaned)
    fields = data.get("fields", {})
    confidences = data.get("field_confidences") or data.get("confidence") or {}
    return {
        "fields": {
            "reference_number": str(fields.get("reference_number") or ""),
            "amount": float(fields.get("amount") or 0.0),
            "sender_name": str(fields.get("sender_name") or ""),
            "timestamp": str(fields.get("timestamp") or ""),
            "source": str(fields.get("source") or ""),
        },
        "field_confidences": {
            "reference_number": float(confidences.get("reference_number") or 0.0),
            "amount": float(confidences.get("amount") or 0.0),
            "sender_name": float(confidences.get("sender_name") or 0.0),
            "timestamp": float(confidences.get("timestamp") or 0.0),
            "source": float(confidences.get("source") or 0.0),
        },
    }
