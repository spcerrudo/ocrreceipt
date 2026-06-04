"""Provider selection is visible so live demos can swap backends via env vars."""

from boilerplate.config import get_settings
from providers.anthropic_provider import AnthropicProvider
from providers.bedrock_provider import BedrockProvider
from providers.google_provider import GoogleProvider
from providers.mock_provider import MockProvider
from providers.openai_provider import OpenAIProvider


def create_provider():
    settings = get_settings()
    provider_key = settings.llm_provider.lower()
    provider_map = {
        "mock": MockProvider,
        "anthropic": AnthropicProvider,
        "claude": AnthropicProvider,
        "openai": OpenAIProvider,
        "google": GoogleProvider,
        "gemini": GoogleProvider,
        "bedrock": BedrockProvider,
    }
    provider_class = provider_map.get(provider_key, MockProvider)
    provider = provider_class(settings.llm_model)
    print_provider_startup(provider)
    return provider


def print_provider_startup(provider) -> None:
    print(f"[PROVIDER] Active LLM: {provider.name} {provider.model}")
    print(f"[PROVIDER] Tool use: {provider.tool_use_mode}")
    print(f"[PROVIDER] Vision: {'supported' if provider.vision_supported else 'not supported'}")
    print(f"[PROVIDER] Fallback: {provider.fallback_mode}")

