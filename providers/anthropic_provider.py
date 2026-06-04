"""Anthropic adapter placeholder with the same shape as production code."""

from providers.mock_provider import MockProvider


class AnthropicProvider(MockProvider):
    name = "Anthropic Claude"
    tool_use_mode = "native"
    vision_supported = True
    fallback_mode = "prompt-based JSON if tool call fails"

