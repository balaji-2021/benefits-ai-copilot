"""Session-scoped Anthropic client with safe application-level errors."""

from collections.abc import Callable
from typing import Any

from app.llm.client import OpenAIClientError

DEFAULT_TIMEOUT_SECONDS = 30.0


class AnthropicClientError(OpenAIClientError):
    """Safe provider error compatible with deterministic LLM fallback."""


def _create_sdk_client(api_key: str, timeout_seconds: float) -> Any:
    try:
        from anthropic import Anthropic
    except ImportError:
        raise AnthropicClientError(
            "The Anthropic SDK is not installed. Install runtime dependencies."
        ) from None
    return Anthropic(api_key=api_key, timeout=timeout_seconds)


class AnthropicClient:
    """Submit a prompt to Claude without retaining credentials or member data."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        sdk_client: Any | None = None,
        client_factory: Callable[[str, float], Any] = _create_sdk_client,
        api_errors: tuple[type[BaseException], ...] = (Exception,),
    ) -> None:
        if not api_key.strip():
            raise AnthropicClientError("Claude integration requires an API key.")
        if not model.strip():
            raise AnthropicClientError("Claude integration requires a model.")
        if timeout_seconds <= 0:
            raise AnthropicClientError("Claude timeout must be greater than zero.")
        self._model = model.strip()
        self._client = sdk_client or client_factory(api_key, timeout_seconds)
        self._api_errors = api_errors

    def create_response(self, prompt: str) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}],
            )
        except self._api_errors:
            raise AnthropicClientError(
                "The Claude request could not be completed."
            ) from None

        text = "".join(
            block.text
            for block in getattr(message, "content", [])
            if getattr(block, "type", None) == "text"
            and isinstance(getattr(block, "text", None), str)
        ).strip()
        if not text:
            raise AnthropicClientError(
                "The Claude response did not contain usable text."
            )
        return text
