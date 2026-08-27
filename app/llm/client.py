"""Small OpenAI SDK wrapper with safe, application-level errors."""

from collections.abc import Callable
from typing import Any

from app.config import Settings, get_settings

DEFAULT_TIMEOUT_SECONDS = 30.0


class OpenAIClientError(RuntimeError):
    """Base error that is safe to display without request or secret details."""


class OpenAIClientConfigurationError(OpenAIClientError):
    """Raised when the OpenAI SDK or wrapper configuration is invalid."""


class OpenAIRequestTimeoutError(OpenAIClientError):
    """Raised when an OpenAI request exceeds the configured timeout."""


class OpenAIRequestError(OpenAIClientError):
    """Raised when the OpenAI API rejects or cannot complete a request."""


def _create_sdk_client(settings: Settings, timeout_seconds: float) -> Any:
    try:
        from openai import OpenAI
    except ImportError:
        raise OpenAIClientConfigurationError(
            "The OpenAI SDK is not installed. Install the runtime dependencies."
        ) from None

    return OpenAI(
        api_key=settings.openai_api_key.get_secret_value(),
        timeout=timeout_seconds,
    )


def _sdk_error_types() -> tuple[tuple[type[BaseException], ...], ...]:
    try:
        from openai import APIError, APITimeoutError
    except ImportError:
        return ((TimeoutError,), ())
    return ((APITimeoutError, TimeoutError), (APIError,))


class OpenAIClient:
    """Submit prompts through the Responses API using configured credentials."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        sdk_client: Any | None = None,
        client_factory: Callable[[Settings, float], Any] = _create_sdk_client,
        timeout_errors: tuple[type[BaseException], ...] | None = None,
        api_errors: tuple[type[BaseException], ...] | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise OpenAIClientConfigurationError(
                "OpenAI timeout_seconds must be greater than zero."
            )

        self._settings = settings or get_settings()
        if (
            self._settings.openai_api_key is None
            or not self._settings.openai_api_key.get_secret_value().strip()
        ):
            raise OpenAIClientConfigurationError(
                "OpenAI integration is disabled because no API key is configured."
            )
        self._timeout_seconds = timeout_seconds
        self._client = sdk_client or client_factory(
            self._settings,
            self._timeout_seconds,
        )
        default_timeout_errors, default_api_errors = _sdk_error_types()
        self._timeout_errors = timeout_errors or default_timeout_errors
        self._api_errors = api_errors or default_api_errors

    def create_response(self, prompt: str) -> str:
        """Return response text while suppressing sensitive SDK error details."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")

        try:
            response = self._client.responses.create(
                model=self._settings.openai_model,
                input=prompt,
                timeout=self._timeout_seconds,
            )
        except self._timeout_errors:
            raise OpenAIRequestTimeoutError(
                "The OpenAI request timed out. Please try again."
            ) from None
        except self._api_errors:
            raise OpenAIRequestError(
                "The OpenAI request could not be completed."
            ) from None

        output_text = getattr(response, "output_text", None)
        if not isinstance(output_text, str) or not output_text.strip():
            raise OpenAIRequestError(
                "The OpenAI response did not contain usable text."
            )
        return output_text
