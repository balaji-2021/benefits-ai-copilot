"""Create provider clients from credentials held only by the caller."""

from typing import Literal, Protocol

from app.config import Settings
from app.llm.anthropic_client import AnthropicClient
from app.llm.client import OpenAIClient

ProviderName = Literal["openai", "claude"]


class ResponseClient(Protocol):
    def create_response(self, prompt: str) -> str: ...


def create_session_client(
    provider: ProviderName,
    api_key: str,
    model: str,
) -> ResponseClient:
    """Create an in-memory provider client without reading or writing secrets."""
    if provider == "openai":
        settings = Settings(OPENAI_API_KEY=api_key, OPENAI_MODEL=model)
        return OpenAIClient(settings)
    return AnthropicClient(api_key, model)
