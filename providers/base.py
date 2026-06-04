"""Provider contract: every LLM backend must look the same to the agent."""

from abc import ABC, abstractmethod
from typing import Any


class BaseProvider(ABC):
    name: str
    model: str
    tool_use_mode: str
    vision_supported: bool
    fallback_mode: str

    @abstractmethod
    def decide_tool(self, context: dict[str, Any], tools: list[dict[str, Any]]) -> dict[str, Any]:
        """Return {'tool_name': str, 'arguments': dict, 'reason': str}."""

    @abstractmethod
    def vision_extract_receipt(self, image_bytes: bytes, filename: str) -> dict[str, Any]:
        """Return OCR-like structured fields when primary OCR confidence is weak."""

    def transparency(self) -> dict[str, Any]:
        return {
            "active_provider": self.name,
            "model_name": self.model,
            "tool_use_mode": self.tool_use_mode,
            "vision_supported": self.vision_supported,
            "fallback": self.fallback_mode,
        }

